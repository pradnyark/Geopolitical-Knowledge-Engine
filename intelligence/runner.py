import hashlib
import json
import logging
import re
import traceback
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

EXTRACTOR_VERSION = "qwen3-high-recall-v2"


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _slug(value):
    value = re.sub(r"[^a-z0-9]+", "-", str(value or "").casefold()).strip("-")
    return value[:80] or "unknown"


def _stable_id(prefix, value):
    return prefix + "_" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]


def load_articles_from_parquet(parquet_dir="data/processed"):
    """Load article metadata from all daily Parquet partitions, newest first."""
    import pandas as pd

    frames = [pd.read_parquet(path) for path in Path(parquet_dir).glob("**/*.parquet")]
    if not frames:
        return []
    frame = pd.concat(frames, ignore_index=True).drop_duplicates("article_id").copy()
    published = pd.to_datetime(frame["published_at"], utc=True, errors="coerce")
    collected = pd.to_datetime(frame["collected_at"], utc=True, errors="coerce")
    frame["_effective_timestamp"] = published.fillna(collected)
    frame = frame.sort_values(
        ["_effective_timestamp", "article_id"],
        ascending=[False, True],
        na_position="last"
    ).drop(columns=["_effective_timestamp"])
    rows = frame.to_dict(orient="records")
    cleaned = []
    for row in rows:
        for key, value in list(row.items()):
            try:
                missing = pd.isna(value)
            except (TypeError, ValueError):
                missing = False
            if isinstance(missing, bool) and missing:
                row[key] = None
            elif hasattr(value, "isoformat"):
                row[key] = value.isoformat()
        cleaned.append(row)
    return cleaned


def _read_analysis_files(articles_dir):
    records = []
    for path in sorted(Path(articles_dir).glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            log.warning("Skipping unreadable analysis record: %s", path, exc_info=True)
    return records


def _write_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _name_key(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def _build_entity_registry(analyses):
    raw = {}
    alias_candidates = defaultdict(set)
    for analysis in analyses:
        for entity in analysis.get("extraction", {}).get("entities", []):
            entity_type = entity["type"]
            key = (entity_type, _name_key(entity["name"]))
            record = raw.setdefault(key, {
                "entity_id": _stable_id("ent", entity_type + "|" + key[1]),
                "name": entity["name"], "entity_type": entity_type,
                "aliases": set(), "descriptions": set(), "evidence": []
            })
            record["aliases"].update(entity.get("aliases", []))
            if entity.get("description"):
                record["descriptions"].add(entity["description"])
            record["evidence"].append({
                "article_id": analysis["article_id"], "url": analysis["url"],
                "quote": entity["evidence_quote"], "source_name": analysis["source_name"]
            })
            for alias in entity.get("aliases", []):
                alias_candidates[(entity_type, _name_key(alias))].add(record["entity_id"])
    for (kind, alias), ids in alias_candidates.items():
        if len(ids) == 1:
            target_id = next(iter(ids))
            for rec in raw.values():
                if rec["entity_id"] == target_id:
                    rec["aliases"].add(alias)
                    break
    name_to_ids = defaultdict(set)
    records = []
    for rec in raw.values():
        records.append({
            "id": rec["entity_id"], "label": rec["name"], "type": rec["entity_type"],
            "aliases": sorted(rec["aliases"]), "descriptions": sorted(rec["descriptions"]),
            "evidence": rec["evidence"], "evidence_count": len(rec["evidence"])
        })
        name_to_ids[_name_key(rec["name"])].add(rec["entity_id"])
        for alias in rec["aliases"]:
            name_to_ids[_name_key(alias)].add(rec["entity_id"])
    unique_name_to_id = {name: next(iter(ids)) for name, ids in name_to_ids.items() if len(ids) == 1}
    return records, unique_name_to_id


def _build_events(analyses, name_to_id):
    grouped = {}
    for analysis in analyses:
        for event in analysis.get("extraction", {}).get("events", []):
            date_part = event.get("event_date") or "undated"
            signature = "|".join([date_part, _name_key(event["title"])])
            event_id = _stable_id("evt", signature)
            record = grouped.setdefault(event_id, {
                "id": event_id, "label": event["title"], "type": "event",
                "event_type": event["event_type"], "event_date": event.get("event_date"),
                "location": event.get("location"), "summary": event["summary"],
                "actor_ids": set(), "evidence": []
            })
            record["evidence"].append({
                "article_id": analysis["article_id"],
                "url": analysis["url"],
                "source_id": analysis.get("source_id") or analysis.get("source_name") or "unknown",
                "source_name": analysis["source_name"],
                "published_at": analysis.get("published_at") or None,
                "quote": event["evidence_quote"]
            })
            for actor in event.get("actors", []):
                actor_id = name_to_id.get(_name_key(actor))
                if actor_id:
                    record["actor_ids"].add(actor_id)
    output = []
    for record in grouped.values():
        evidence = record["evidence"]
        source_ids = sorted({str(item.get("source_id") or item.get("source_name") or "unknown") for item in evidence})
        source_names = sorted({str(item.get("source_name") or "Unknown source") for item in evidence})
        timestamps = []
        for item in evidence:
            raw_timestamp = item.get("published_at")
            if not raw_timestamp:
                continue
            try:
                parsed = datetime.fromisoformat(str(raw_timestamp).replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                timestamps.append(parsed.astimezone(timezone.utc))
            except (TypeError, ValueError):
                continue
        first_reported = min(timestamps).isoformat() if timestamps else None
        output.append({
            **record,
            "actor_ids": sorted(record["actor_ids"]),
            "evidence_count": len(evidence),
            "source_count": len(source_ids),
            "source_ids": source_ids,
            "source_names": source_names,
            "first_reported_at": first_reported,
        })
    return output


def _build_relationships(analyses, name_to_id, events):
    grouped = {}
    for analysis in analyses:
        extraction = analysis.get("extraction", {})
        for relation in extraction.get("relationships", []):
            subject = name_to_id.get(_name_key(relation["subject"]))
            target = name_to_id.get(_name_key(relation["object"]))
            if not subject or not target or subject == target:
                continue
            relation_id = _stable_id("rel", "|".join([subject, relation["predicate"], target]))
            record = grouped.setdefault(relation_id, {
                "id": relation_id, "source": subject, "predicate": relation["predicate"],
                "target": target, "evidence": []
            })
            record["evidence"].append({
                "article_id": analysis["article_id"], "url": analysis["url"],
                "source_name": analysis["source_name"], "quote": relation["evidence_quote"],
                "model_confidence": relation["confidence"]
            })
    for event in events:
        for actor_id in event["actor_ids"]:
            rel_id = _stable_id("rel", "|".join([event["id"], "INVOLVES", actor_id]))
            grouped.setdefault(rel_id, {
                "id": rel_id, "source": event["id"], "predicate": "INVOLVES",
                "target": actor_id, "evidence": event["evidence"]
            })
    output = []
    for record in grouped.values():
        evidence = record["evidence"]
        confidence = [e["model_confidence"] for e in evidence if "model_confidence" in e]
        output.append({
            **record, "evidence_count": len(evidence),
            "mean_model_confidence": (sum(confidence) / len(confidence)) if confidence else None
        })
    return output


def _graph_metrics(nodes, edges):
    node_ids = {n["id"] for n in nodes}
    adjacency = {node_id: set() for node_id in node_ids}
    for edge in edges:
        a, b = edge["source"], edge["target"]
        if a in node_ids and b in node_ids and a != b:
            adjacency[a].add(b)
            adjacency[b].add(a)
    visited, components = set(), 0
    for node_id in node_ids:
        if node_id in visited:
            continue
        components += 1
        queue = deque([node_id])
        visited.add(node_id)
        while queue:
            current = queue.popleft()
            for neighbor in adjacency[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
    degrees = [len(v) for v in adjacency.values()]
    n, m = len(node_ids), sum(degrees) / 2
    return {
        "nodes": n, "edges": len(edges), "connected_components": components,
        "isolated_nodes": sum(1 for d in degrees if d == 0),
        "average_degree": (sum(degrees) / n) if n else 0,
        "maximum_degree": max(degrees, default=0),
        "density": (2 * m / (n * (n - 1))) if n > 1 else 0,
        "nodes_by_type": dict(Counter(node["type"] for node in nodes)),
        "edges_by_predicate": dict(Counter(edge["predicate"] for edge in edges)),
    }


def rebuild_graph(analyses, output_root="."):
    root = Path(output_root)
    entities, name_to_id = _build_entity_registry(analyses)
    events = _build_events(analyses, name_to_id)
    relationships = _build_relationships(analyses, name_to_id, events)
    nodes = entities + [{
        "id": event["id"], "label": event["label"], "type": "event",
        "event_type": event["event_type"], "event_date": event["event_date"],
        "location": event["location"], "summary": event["summary"],
        "evidence_count": event["evidence_count"],
        "source_count": event.get("source_count", 0),
        "source_names": event.get("source_names", []),
        "first_reported_at": event.get("first_reported_at")
    } for event in events]
    metrics = _graph_metrics(nodes, relationships)
    graph = {
        "schema_version": "1.0", "generated_at": _now(),
        "method": "evidence-grounded article extraction; no forecasting",
        "nodes": nodes, "edges": relationships, "metrics": metrics
    }
    _write_jsonl(root / "data/intelligence/entities.jsonl", entities)
    _write_jsonl(root / "data/intelligence/events.jsonl", events)
    _write_jsonl(root / "data/intelligence/relationships.jsonl", relationships)
    graph_path = root / "data/graph/graph.json"
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
    return graph


def _analysis_priority(article):
    """Rank geopolitical reporting ahead of incidental general-news feed noise."""
    topic_weights = {
        "conflict_security": 8,
        "diplomacy": 7,
        "humanitarian_health": 7,
        "trade_supply_chains": 6,
        "energy_resources": 6,
        "economy_finance": 5,
    }
    topics = {
        item.strip() for item in str(article.get("topics") or "").split(",") if item.strip()
    }
    score = sum(topic_weights.get(topic, 0) for topic in topics)
    text = " ".join(str(article.get(key) or "") for key in ("title", "summary")).casefold()
    direct_terms = (
        "government", "president", "minister", "parliament", "sanctions",
        "ceasefire", "military", "border", "nuclear", "refugee", "election",
        "foreign ministry", "foreign minister", "security council", "treaty",
        "diplomat", "trade deal", "humanitarian", "armed forces", "missile",
        "naval", "summit", "peacekeeping", "wfp", "ocha", "iaea"
    )
    score += sum(2 for term in direct_terms if term in text)
    if article.get("source_class") in {
        "intergovernmental", "government_primary_source", "conflict_research"
    }:
        score += 2
    return score


def run_analysis(articles, generate, output_root=".", max_articles=25,
                 model_id="Qwen/Qwen3-1.7B", max_workers=1):
    """Analyze newest unprocessed articles and retain actionable failure diagnostics."""
    root = Path(output_root)
    articles_dir = root / "data/intelligence/articles"
    articles_dir.mkdir(parents=True, exist_ok=True)
    # Retry records written by the earlier low-recall extractor. Only records
    # with the current extractor version are considered complete.
    already = set()
    for path in articles_dir.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if record.get("extractor_version") == EXTRACTOR_VERSION:
            already.add(str(record.get("article_id") or path.stem))
    pending = []
    seen_ids = set()
    for article in articles:
        article_id = str(article.get("article_id") or "")
        if not article_id or article_id in already or article_id in seen_ids:
            continue
        if not str(article.get("title") or "").strip() and not str(article.get("summary") or "").strip():
            continue
        seen_ids.add(article_id)
        pending.append(article)

    # Compare timestamps as UTC instants, not strings: source timestamps may
    # carry different UTC offsets. Missing publication times fall back to collection.
    def _recency_key(article):
        raw_timestamp = article.get("published_at") or article.get("collected_at")
        try:
            timestamp = datetime.fromisoformat(
                str(raw_timestamp).replace("Z", "+00:00")
            )
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            timestamp = timestamp.astimezone(timezone.utc)
        except (TypeError, ValueError):
            timestamp = datetime.min.replace(tzinfo=timezone.utc)
        return timestamp, str(article.get("article_id") or "")

    pending.sort(
        key=lambda article: (_analysis_priority(article), _recency_key(article)),
        reverse=True
    )

    from .prompts import build_extraction_prompt, build_extraction_retry_prompt
    from .validation import validate_extraction

    selected = pending[:max(0, int(max_articles))]
    def process_article(article):
        article_id = str(article["article_id"])
        raw_attempts = []
        try:
            raw = generate(build_extraction_prompt(article))
            raw_attempts.append(raw)
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                raise ValueError("Model generation returned an empty response.")
            extraction = validate_extraction(raw, article)
            supported_count = (
                len(extraction["entities"])
                + len(extraction["events"])
                + len(extraction["relationships"])
            )
            from .text import clean_article_text
            source_text = " ".join(part for part in (
                clean_article_text(article.get("title")),
                clean_article_text(article.get("summary"))
            ) if part)
            if supported_count == 0 and len(source_text) >= 100:
                # Retry once with a shorter prompt when the model responds with
                # valid JSON but no evidence-supported facts.
                retry_raw = generate(build_extraction_retry_prompt(article))
                raw_attempts.append(retry_raw)
                if retry_raw is None or (isinstance(retry_raw, str) and not retry_raw.strip()):
                    raise ValueError("Targeted extraction retry returned an empty response.")
                retry_extraction = validate_extraction(retry_raw, article)
                retry_supported_count = (
                    len(retry_extraction["entities"])
                    + len(retry_extraction["events"])
                    + len(retry_extraction["relationships"])
                )
                if retry_supported_count:
                    extraction = retry_extraction
                else:
                    uncertainty = "; ".join(retry_extraction.get("uncertainties", [])[:2])
                    detail = f" Model uncertainty: {uncertainty}" if uncertainty else ""
                    raise ValueError(
                        "The model returned zero supported entities, events and relationships "
                        "after the initial prompt and targeted retry for an article with "
                        f"{len(source_text)} characters of source text."
                        + detail
                    )
            analysis = {
                "extractor_version": EXTRACTOR_VERSION,
                "article_id": article_id,
                "source_id": str(article.get("source_id") or ""),
                "source_name": str(article.get("source_name") or ""),
                "url": str(article.get("url") or ""),
                "published_at": str(article.get("published_at") or ""),
                "title": str(article.get("title") or ""),
                "summary": str(article.get("summary") or ""),
                "analyzed_at": _now(),
                "model_id": model_id,
                "priority_score": _analysis_priority(article),
                "extraction": extraction,
            }
            target = articles_dir / f"{_slug(article_id)}.json"
            target.write_text(
                json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return analysis, None
        except Exception as exc:
            error_text = str(exc).strip() or repr(exc) or type(exc).__name__
            failure = {
                "article_id": article_id,
                "error_type": type(exc).__name__,
                "error": f"{type(exc).__name__}: {error_text}"[:500],
                "traceback": traceback.format_exc(limit=8)[-1800:],
                "raw_response_previews": [str(item)[:700] for item in raw_attempts],
            }
            log.exception("Analysis failed for article %s", article_id)
            return None, failure

    workers = max(1, min(int(max_workers), len(selected) or 1))
    if workers == 1:
        results = [process_article(article) for article in selected]
    else:
        # Use concurrency only for hosted endpoints; Colab defaults to one worker
        # to avoid competing for the same local GPU memory.
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(process_article, selected))
    successful = [analysis for analysis, failure in results if analysis is not None]
    failed = [failure for analysis, failure in results if failure is not None]
    processed = len(successful)

    analyses = _read_analysis_files(articles_dir)
    current_analyses = [
        item for item in analyses
        if item.get("extractor_version") == EXTRACTOR_VERSION
    ]
    supported_analyses = [
        item for item in current_analyses
        if any(
            item.get("extraction", {}).get(key)
            for key in ("entities", "events", "relationships")
        )
    ]
    graph_path = root / "data/graph/graph.json"
    if supported_analyses:
        graph = rebuild_graph(supported_analyses, root)
    elif graph_path.exists():
        # A failed first inference run must not erase a previously published graph.
        try:
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            if not isinstance(graph, dict) or not isinstance(graph.get("metrics"), dict):
                raise ValueError("Existing graph snapshot is incomplete")
        except (OSError, json.JSONDecodeError, ValueError):
            graph = rebuild_graph([], root)
    else:
        graph = rebuild_graph([], root)
    report_dir = root / "reports/analysis"
    report_dir.mkdir(parents=True, exist_ok=True)
    run_time = datetime.now(timezone.utc).replace(microsecond=0)
    today = run_time.date().isoformat()
    run_stamp = run_time.strftime("%Y-%m-%dT%H-%M-%SZ")
    if selected and failed and processed == 0:
        run_status = "failed"
    elif failed:
        run_status = "completed_with_errors"
    else:
        run_status = "completed"
    summary = {
        "schema_version": 2,
        "date_utc": today,
        "run_status": run_status,
        "model_id": model_id,
        "run_at_utc": run_time.isoformat(),
        "max_workers": workers,
        "articles_attempted_this_run": len(selected),
        "articles_processed_this_run": processed,
        "articles_failed_this_run": len(failed),
        "articles_analyzed_total": len(current_analyses),
        "articles_with_supported_extraction_total": len(supported_analyses),
        "articles_with_no_supported_extraction_total": max(0, len(current_analyses) - len(supported_analyses)),
        "pending_articles": max(0, len(pending) - processed),
        "newest_selected_published_at": (
            str(selected[0].get("published_at") or selected[0].get("collected_at") or "") if selected else None
        ),
        "oldest_selected_published_at": (
            str(selected[-1].get("published_at") or selected[-1].get("collected_at") or "") if selected else None
        ),
        "graph_metrics": graph["metrics"],
        "failures": failed
    }
    summary["run_metrics"] = {
        "entities": sum(len(item["extraction"]["entities"]) for item in successful),
        "events": sum(len(item["extraction"]["events"]) for item in successful),
        "relationships": sum(len(item["extraction"]["relationships"]) for item in successful)
    }
    serialized = json.dumps(summary, indent=2)
    (report_dir / f"{today}.json").write_text(serialized, encoding="utf-8")
    runs_dir = report_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / f"{run_stamp}.json").write_text(serialized, encoding="utf-8")
    md = [
        f"# Intelligence extraction report — {today}", "",
        f"- Run status: **{run_status}**",
        f"- Model: {model_id}",
        f"- Articles attempted: {len(selected)}",
        f"- Newly analyzed: {processed}",
        f"- Failed: {len(failed)}",
        f"- Total analyzed articles: {len(current_analyses)}",
        f"- Extracted entities/events/relationships this run: "
        f"{summary['run_metrics']['entities']}/{summary['run_metrics']['events']}/{summary['run_metrics']['relationships']}",
        f"- Pending articles: {summary['pending_articles']}", "",
        "## Knowledge graph",
        f"- Nodes: {graph['metrics']['nodes']}",
        f"- Edges: {graph['metrics']['edges']}",
        f"- Connected components: {graph['metrics']['connected_components']}",
        f"- Isolated nodes: {graph['metrics']['isolated_nodes']}", ""
    ]
    if failed:
        md.extend(["## Failure diagnostics", ""])
        md.extend(
            f"- {item['article_id']}: {item['error']}" for item in failed
        )
        md.append("")
    md.append("> All extracted records require verbatim source evidence. The model does not forecast future events in Phase 2.")
    markdown = "\n".join(md) + "\n"
    (report_dir / f"{today}.md").write_text(markdown, encoding="utf-8")
    (runs_dir / f"{run_stamp}.md").write_text(markdown, encoding="utf-8")
    return summary
