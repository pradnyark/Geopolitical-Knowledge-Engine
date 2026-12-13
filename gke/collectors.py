import logging
import time
import requests
from concurrent.futures import ThreadPoolExecutor
from .normalize import clean_text, canonicalize_url, normalize_datetime, fingerprint, stable_id
from .models import Article, utc_now_iso

log = logging.getLogger(__name__)

def _request_with_retry(url, *, params=None, timeout=20, headers=None,
                        max_retries=2, backoff_seconds=3):
    """Retry only transient HTTP failures and 429s; never retry malformed feed content."""
    last_response = None
    for attempt in range(max(0, int(max_retries)) + 1):
        response = requests.get(url, params=params, timeout=timeout, headers=headers)
        last_response = response
        if response.status_code != 429 and response.status_code < 500:
            response.raise_for_status()
            return response
        if attempt >= max_retries:
            response.raise_for_status()
        retry_after = response.headers.get("Retry-After", "")
        try:
            delay = min(20, max(1, int(retry_after)))
        except (TypeError, ValueError):
            delay = min(20, max(1, int(backoff_seconds) * (2 ** attempt)))
        log.warning("Transient response %s from %s; retrying in %s seconds",
                    response.status_code, url, delay)
        time.sleep(delay)
    last_response.raise_for_status()

def _article(source_id, source_name, url, title, published, summary, method, language="und"):
    title, summary = clean_text(title), clean_text(summary)
    canonical = canonicalize_url(url)
    fp = fingerprint(title, summary)
    return Article(
        article_id=stable_id(source_id, canonical, fp),
        title=title[:500], source_id=source_id, source_name=source_name,
        url=url, canonical_url=canonical, published_at=normalize_datetime(published),
        collected_at=utc_now_iso(), summary=summary[:500],
        language=language or "und", topics="", collection_method=method,
        content_fingerprint=fp,
    )

def fetch_rss(feed, timeout=20, user_agent="GeopoliticalKnowledgeEngine/0.1",
              max_retries=2, backoff_seconds=3):
    import feedparser
    response = _request_with_retry(
        feed["url"], timeout=timeout, headers={"User-Agent": user_agent},
        max_retries=max_retries, backoff_seconds=backoff_seconds
    )
    parsed = feedparser.parse(response.content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Could not parse feed {feed['id']}: {parsed.bozo_exception}")
    records = []
    for entry in parsed.entries:
        records.append(_article(
            feed["id"], feed.get("name", feed["id"]), entry.get("link", ""),
            entry.get("title", ""), entry.get("published") or entry.get("updated"),
            entry.get("summary", entry.get("description", "")), "rss",
            entry.get("language", "und")
        ))
    return records

def fetch_gdelt(endpoint, query, timespan="24h", max_records=250, timeout=20,
                user_agent="GeopoliticalKnowledgeEngine/0.1", max_retries=2,
                backoff_seconds=3):
    params = {"query": query, "mode": "ArtList", "format": "json",
              "timespan": timespan, "maxrecords": max_records, "sort": "HybridRel"}
    response = _request_with_retry(
        endpoint, params=params, timeout=timeout, headers={"User-Agent": user_agent},
        max_retries=max_retries, backoff_seconds=backoff_seconds
    )
    records = []
    for item in response.json().get("articles", []):
        records.append(_article(
            "gdelt", item.get("domain", "GDELT"), item.get("url", ""),
            item.get("title", ""), item.get("seendate"), item.get("title", ""),
            "gdelt", item.get("language", "und")
        ))
    return records

def collect_all(source_config, settings, budget,
                query="(geopolitics OR diplomacy OR sanctions OR conflict OR trade OR energy)"):
    cfg = settings.get("collection", {})
    timeout = int(cfg.get("request_timeout_seconds", 20))
    retries = int(cfg.get("max_retries", 2))
    backoff = int(cfg.get("retry_backoff_seconds", 3))
    ua = cfg.get("user_agent", "GeopoliticalKnowledgeEngine/0.1")
    max_per_source = int(cfg.get("per_source_max", 20))
    gathered, errors = [], []
    rss = source_config.get("rss", {})
    if rss.get("enabled", True):
        feeds = rss.get("feeds", [])
        workers = max(1, min(int(cfg.get("feed_fetch_workers", 8)), len(feeds) or 1))

        def fetch_one(feed):
            try:
                return feed, fetch_rss(feed, timeout, ua, retries, backoff)[:max_per_source], None
            except Exception as exc:
                return feed, [], exc

        # Fetch feeds concurrently, but consume results in configured order so
        # the source-fair round-robin selection remains deterministic.
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for feed, records, error in pool.map(fetch_one, feeds):
                gathered.extend(records)
                if error is not None:
                    log.warning("RSS source %s failed: %s", feed.get("id"), error)
                    errors.append({"source": feed.get("id"), "error": str(error)[:300]})
    gdelt = source_config.get("gdelt", {})
    if gdelt.get("enabled", True):
        try:
            gathered.extend(fetch_gdelt(
                gdelt["endpoint"], query=query,
                timespan=cfg.get("gdelt_timespan", "24h"),
                max_records=min(int(cfg.get("gdelt_max_records", 250)), max(1, budget)),
                timeout=timeout, user_agent=ua, max_retries=retries,
                backoff_seconds=backoff
            ))
        except Exception as exc:
            log.warning("GDELT failed: %s", exc)
            errors.append({"source": "gdelt", "error": str(exc)[:300]})
    # Deduplicate across the whole source pool first, then allocate the daily
    # budget round-robin. A high-volume feed must not crowd out smaller regions
    # or primary institutional sources.
    from collections import defaultdict
    by_source, seen = defaultdict(list), set()
    for article in gathered:
        key = article.canonical_url or article.content_fingerprint
        if not article.title or not key or key in seen:
            continue
        seen.add(key)
        by_source[article.source_id].append(article)

    for source_articles in by_source.values():
        source_articles.sort(
            key=lambda a: (a.published_at or "", a.article_id), reverse=True
        )

    selected = []
    source_order = list(by_source)
    while len(selected) < max(0, int(budget)):
        added_this_round = False
        for source_id in source_order:
            queue = by_source[source_id]
            if queue and len(selected) < max(0, int(budget)):
                selected.append(queue.pop(0))
                added_this_round = True
        if not added_this_round:
            break
    return selected, errors
