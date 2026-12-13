import json
import sys
from pathlib import Path

from intelligence.text import clean_article_text

ROOT = Path(__file__).resolve().parents[1]
ANALYSES = ROOT / "data/intelligence/articles"
GRAPH = ROOT / "data/graph/graph.json"
REPORTS = ROOT / "reports/analysis"


def normalized(value):
    return " ".join(str(value or "").split()).casefold()


def validate_run_summary(report):
    """Reject a modern run that attempted articles but failed to analyze any."""
    problems = []
    if int(report.get("schema_version", 1) or 1) < 2:
        return problems
    attempted = int(report.get("articles_attempted_this_run", 0) or 0)
    processed = int(report.get("articles_processed_this_run", 0) or 0)
    failed = int(report.get("articles_failed_this_run", 0) or 0)
    if attempted != processed + failed:
        problems.append(
            f"analysis report: attempted ({attempted}) != processed ({processed}) + failed ({failed})"
        )
    if attempted > 0 and processed == 0 and failed == attempted:
        problems.append("analysis report: every attempted article failed; inspect failure diagnostics")
    for failure in report.get("failures", []):
        if not failure.get("error_type") or not failure.get("error"):
            problems.append(
                f"analysis report: failure for {failure.get('article_id', 'unknown')} has no diagnostic"
            )
    return problems


def main():
    problems = []
    files = sorted(ANALYSES.glob("*.json"))
    for path in files:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            extraction = record["extraction"]
            source_text = normalized(
                clean_article_text(record.get("title", ""))
                + " "
                + clean_article_text(record.get("summary", ""))
            )
            entities = {e["name"].casefold() for e in extraction.get("entities", [])}
            for entity in extraction.get("entities", []):
                quote = normalized(entity.get("evidence_quote"))
                if not quote or quote not in source_text or entity["name"].casefold() not in quote:
                    problems.append(f"{path.name}: unsupported entity evidence for {entity.get('name')}")
            for event in extraction.get("events", []):
                quote = normalized(event.get("evidence_quote"))
                if not quote or quote not in source_text:
                    problems.append(f"{path.name}: unsupported event evidence for {event.get('title')}")
            for relation in extraction.get("relationships", []):
                quote = normalized(relation.get("evidence_quote"))
                if (not quote or quote not in source_text
                        or relation["subject"].casefold() not in quote
                        or relation["object"].casefold() not in quote
                        or relation["subject"].casefold() not in entities
                        or relation["object"].casefold() not in entities):
                    problems.append(f"{path.name}: unsupported relationship evidence")
        except Exception as exc:
            problems.append(f"{path.name}: invalid analysis record: {exc}")

    # Validate the newest report only. Older failed runs remain useful history and
    # should not block a later successful run from publishing its artifacts.
    report_files = sorted(REPORTS.glob("*.json"))
    if report_files:
        latest_report = report_files[-1]
        try:
            report = json.loads(latest_report.read_text(encoding="utf-8"))
            problems.extend(validate_run_summary(report))
        except Exception as exc:
            problems.append(f"{latest_report.name}: invalid analysis run report: {exc}")

    if GRAPH.exists():
        try:
            graph = json.loads(GRAPH.read_text(encoding="utf-8"))
            node_ids = {node["id"] for node in graph.get("nodes", [])}
            for edge in graph.get("edges", []):
                if edge.get("source") not in node_ids or edge.get("target") not in node_ids:
                    problems.append(f"graph: dangling edge {edge.get('id')}")
            metrics = graph.get("metrics", {})
            if metrics.get("nodes") != len(node_ids):
                problems.append("graph: node metric does not match node list")
            if metrics.get("edges") != len(graph.get("edges", [])):
                problems.append("graph: edge metric does not match edge list")
        except Exception as exc:
            problems.append(f"graph: invalid graph snapshot: {exc}")
    elif files:
        problems.append("analysis article files exist but graph.json is missing")

    if problems:
        print("\n".join(problems))
        return 1
    print(f"Validated {len(files)} article analyses; latest run report and graph snapshot checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
