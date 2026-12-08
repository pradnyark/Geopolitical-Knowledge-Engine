import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANALYSES = ROOT / "data/intelligence/articles"
GRAPH = ROOT / "data/graph/graph.json"

def normalized(value):
    return " ".join(str(value or "").split()).casefold()

def main():
    problems = []
    files = sorted(ANALYSES.glob("*.json"))
    for path in files:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            extraction = record["extraction"]
            source_text = normalized(record.get("title", "") + " " + record.get("summary", ""))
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
    print(f"Validated {len(files)} article analyses; graph snapshot checks passed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
