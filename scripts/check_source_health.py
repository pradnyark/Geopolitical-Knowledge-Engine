#!/usr/bin/env python3
"""Check configured RSS endpoints and publish a compact feed-health report."""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests
import yaml

DEFAULT_UA = "GeopoliticalKnowledgeEngine/0.1 (RSS health monitor)"

def latest_entry_time(entries):
    for entry in entries:
        for key in ("published_parsed", "updated_parsed"):
            value = entry.get(key)
            if value:
                try:
                    return datetime(*value[:6], tzinfo=timezone.utc).isoformat()
                except (TypeError, ValueError):
                    pass
    return None

def check_feed(feed, timeout=15):
    record = {
        "feed_id": feed.get("id", "unknown"),
        "name": feed.get("name", feed.get("id", "unknown")),
        "url": feed.get("url", ""),
        "region": feed.get("region", "unspecified"),
        "source_class": feed.get("source_class", "unspecified"),
        "checked_at": datetime.now(timezone.utc).isoformat(),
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
        record["latest_published_at"] = latest_entry_time(parsed.entries)
        record["parser_warning"] = str(parsed.bozo_exception)[:300] if parsed.bozo else None
        if not parsed.entries:
            record["status"] = "failed"
            record["error"] = record["parser_warning"] or "Feed returned no entries"
        elif parsed.bozo:
            record["status"] = "degraded"
            record["error"] = record["parser_warning"]
        else:
            record["status"] = "healthy"
            record["error"] = None
    except Exception as exc:
        record["status"] = "failed"
        record["error"] = str(exc)[:500]
        record.setdefault("article_count", 0)
        record.setdefault("latest_published_at", None)
    return record

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/sources.yaml")
    parser.add_argument("--output", default="reports/source-health")
    parser.add_argument("--timeout", type=int, default=15)
    args = parser.parse_args()

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8")) or {}
    feeds = config.get("rss", {}).get("feeds", [])
    records = [check_feed(feed, args.timeout) for feed in feeds]
    now = datetime.now(timezone.utc)
    summary = {
        "checked_at": now.isoformat(),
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

    print(json.dumps({k: summary[k] for k in ("total_feeds", "healthy", "degraded", "failed")}, indent=2))
    for record in records:
        print(f'{record["status"]:8} {record["feed_id"]:20} {record.get("article_count", 0):4} entries')
    # Feed outages are reported but do not fail the overall monitor job; collection
    # from other feeds should continue when one publisher changes its endpoint.
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
