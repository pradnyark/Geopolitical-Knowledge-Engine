#!/usr/bin/env python3
"""Check RSS reachability, parseability, volume and publication freshness."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests
import yaml

DEFAULT_UA = "GeopoliticalKnowledgeEngine/0.1 (RSS health monitor)"
DEFAULT_FRESHNESS_HOURS = 96


def latest_entry_time(entries):
    """Return the newest parseable publication/update timestamp in an RSS feed."""
    timestamps = []
    for entry in entries:
        for key in ("published_parsed", "updated_parsed"):
            value = entry.get(key)
            if value:
                try:
                    timestamps.append(datetime(*value[:6], tzinfo=timezone.utc))
                    break
                except (TypeError, ValueError):
                    continue
    return max(timestamps).isoformat() if timestamps else None


def check_feed(feed, timeout=15, freshness_hours=DEFAULT_FRESHNESS_HOURS):
    checked_at = datetime.now(timezone.utc)
    record = {
        "feed_id": feed.get("id", "unknown"),
        "name": feed.get("name", feed.get("id", "unknown")),
        "url": feed.get("url", ""),
        "region": feed.get("region", "unspecified"),
        "source_class": feed.get("source_class", "unspecified"),
        "checked_at": checked_at.isoformat(),
        "freshness_threshold_hours": freshness_hours,
    }
    try:
        response = requests.get(
            record["url"], timeout=timeout,
            headers={"User-Agent": DEFAULT_UA},
        )
        record["http_status"] = response.status_code
        response.raise_for_status()
        parsed = feedparser.parse(response.content)
        record["article_count"] = len(parsed.entries)
        latest = latest_entry_time(parsed.entries)
        record["latest_published_at"] = latest
        record["parser_warning"] = str(parsed.bozo_exception)[:300] if parsed.bozo else None
        if not parsed.entries:
            record["status"] = "failed"
            record["error"] = record["parser_warning"] or "Feed returned no entries"
        elif parsed.bozo:
            record["status"] = "degraded"
            record["error"] = record["parser_warning"]
        elif not latest:
            record["status"] = "degraded"
            record["error"] = "Feed has entries but no parseable publication timestamp"
        else:
            latest_dt = datetime.fromisoformat(latest)
            age_hours = max(0.0, (checked_at - latest_dt).total_seconds() / 3600)
            record["age_hours"] = round(age_hours, 1)
            if age_hours > freshness_hours:
                record["status"] = "degraded"
                record["error"] = (
                    f"Newest item is {age_hours:.1f} hours old "
                    f"(freshness threshold: {freshness_hours} hours)"
                )
            else:
                record["status"] = "healthy"
                record["error"] = None
    except Exception as exc:
        record["status"] = "failed"
        error_text = str(exc).strip() or repr(exc)
        record["error"] = f"{type(exc).__name__}: {error_text}"[:500]
        record.setdefault("article_count", 0)
        record.setdefault("latest_published_at", None)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/sources.yaml")
    parser.add_argument("--output", default="reports/source-health")
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--freshness-hours", type=int, default=DEFAULT_FRESHNESS_HOURS)
    args = parser.parse_args()
    if args.freshness_hours <= 0:
        parser.error("--freshness-hours must be greater than zero")

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8")) or {}
    feeds = config.get("rss", {}).get("feeds", [])
    records = [check_feed(feed, args.timeout, args.freshness_hours) for feed in feeds]
    now = datetime.now(timezone.utc)
    summary = {
        "checked_at": now.isoformat(),
        "freshness_threshold_hours": args.freshness_hours,
        "total_feeds": len(records),
        "healthy": sum(r["status"] == "healthy" for r in records),
        "degraded": sum(r["status"] == "degraded" for r in records),
        "failed": sum(r["status"] == "failed" for r in records),
        "feeds": records,
    }
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    (out / "latest.json").write_text(serialized, encoding="utf-8")
    (out / (now.date().isoformat() + ".json")).write_text(serialized, encoding="utf-8")

    print(json.dumps({k: summary[k] for k in (
        "total_feeds", "healthy", "degraded", "failed", "freshness_threshold_hours"
    )}, indent=2))
    for record in records:
        age = f", {record['age_hours']:.1f}h old" if "age_hours" in record else ""
        print(f"{record['status']:8} {record['feed_id']:20} {record.get('article_count', 0):4} entries{age}")
    # A single publisher outage must not stop collection from other feeds.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
