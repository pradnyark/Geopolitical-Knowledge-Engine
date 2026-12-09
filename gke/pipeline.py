from pathlib import Path
from datetime import datetime, timezone
import json
import random

from .config import load_config
from .collectors import collect_all
from .topic_classifier import classify_topics
from .storage import save_articles, database_stats, parquet_archive_stats


def choose_budget(settings, seed=None):
    cfg = settings.get("collection", {})
    low, high = int(cfg.get("daily_budget_min", 25)), int(cfg.get("daily_budget_max", 60))
    if low < 0 or high < low:
        raise ValueError("Invalid daily budget range")
    rng = random.Random(seed)
    return rng.randint(low, high) if cfg.get("randomize_budget", True) else high


def run_pipeline(config_dir="config", seed=None):
    config = load_config(config_dir)
    settings, sources, topics = config["settings"], config["sources"], config["topics"]
    budget = choose_budget(settings, seed)
    articles, errors = collect_all(sources, settings, budget)
    for article in articles:
        article.topics = ",".join(classify_topics(article.title, article.summary, topics))
    storage = settings.get("storage", {})
    database = storage.get("database", "data/gke.duckdb")
    parquet_dir = storage.get("parquet_dir", "data/processed")
    inserted = save_articles(articles, database, parquet_dir)
    now = datetime.now(timezone.utc)

    source_profiles = {
        feed["id"]: {
            "name": feed.get("name", feed["id"]),
            "region": feed.get("region", "unspecified"),
            "source_class": feed.get("source_class", "unspecified"),
        }
        for feed in (sources.get("rss", {}).get("feeds", []) or [])
    }
    source_counts = {}
    for article in articles:
        source_id = article.source_id
        profile = source_profiles.get(source_id, {
            "name": article.source_name, "region": "unspecified",
            "source_class": "discovery_or_other"
        })
        item = source_counts.setdefault(source_id, {**profile, "articles": 0})
        item["articles"] += 1

    runtime_database = database_stats(database)
    archive = parquet_archive_stats(parquet_dir)
    report = {
        "date_utc": now.date().isoformat(), "budget": budget,
        "collected": len(articles), "inserted": inserted, "errors": errors,
        "database": runtime_database,
        "archive": archive,
        "topics": {}, "source_coverage": source_counts,
    }
    for article in articles:
        for topic in filter(None, article.topics.split(",")):
            report["topics"][topic] = report["topics"].get(topic, 0) + 1
    report_dir = Path(storage.get("reports_dir", "reports/daily"))
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / f"{now.date().isoformat()}.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    lines = [
        f"# Daily ingestion report — {now.date().isoformat()}", "",
        f"- Randomized budget: **{budget}**",
        f"- Articles collected today: **{len(articles)}**",
        f"- New records inserted into this run's DuckDB: **{inserted}**",
        f"- Total unique Parquet archive records: **{archive['articles']}**",
        f"- Distinct archived sources: **{archive['sources']}**",
        f"- Parquet partitions: **{archive['partitions']}**",
        f"- Runtime DuckDB records (this workflow run only): **{runtime_database['articles']}**", "",
        "## Topic tags",
    ]
    lines += [f"- {k}: {v}" for k, v in sorted(report["topics"].items())] or ["- No topic matches."]
    lines += ["", "## Source coverage", ""]
    lines += [
        f"- {item['name']} ({item['region']}; {item['source_class']}): {item['articles']}"
        for _, item in sorted(source_counts.items())
    ] or ["- No source records collected."]
    lines += ["", "## Source errors", ""]
    lines += [f"- {e['source']}: {e['error']}" for e in errors] or ["- None reported."]
    lines += ["", "> Topic tags are keyword-based triage labels, not LLM analysis or verified event classifications."]
    (report_dir / f"{now.date().isoformat()}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report
