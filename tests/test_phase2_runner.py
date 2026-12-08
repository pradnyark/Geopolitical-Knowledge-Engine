import json
from intelligence.runner import run_analysis

def test_runner_is_incremental_and_builds_graph(tmp_path):
    quote = "India and Japan signed a new trade agreement"
    article = {
        "article_id": "article-0001", "source_id": "test", "source_name": "Test Source",
        "url": "https://example.org/story", "published_at": "2026-12-08T10:00:00+00:00",
        "title": quote, "summary": "Officials announced the agreement in New Delhi."
    }
    payload = {
        "entities": [
            {"name": "India", "type": "country", "aliases": [], "description": "Country", "evidence_quote": quote},
            {"name": "Japan", "type": "country", "aliases": [], "description": "Country", "evidence_quote": quote}
        ],
        "events": [{
            "title": "India-Japan trade agreement", "event_type": "trade",
            "event_date": "2026-12-08", "location": "New Delhi",
            "summary": "India and Japan signed a trade agreement.",
            "actors": ["India", "Japan"], "evidence_quote": quote
        }],
        "relationships": [{
            "subject": "India", "predicate": "TRADES_WITH", "object": "Japan",
            "confidence": 0.8, "evidence_quote": quote
        }],
        "uncertainties": []
    }
    def fake_generate(_prompt):
        return json.dumps(payload)

    result = run_analysis([article], fake_generate, output_root=tmp_path, max_articles=1)
    assert result["articles_processed_this_run"] == 1
    assert result["graph_metrics"]["nodes"] == 3
    assert result["graph_metrics"]["edges"] == 3

    def should_not_run(_prompt):
        raise AssertionError("Previously processed articles should be skipped")
    repeated = run_analysis([article], should_not_run, output_root=tmp_path, max_articles=1)
    assert repeated["articles_processed_this_run"] == 0
    assert repeated["articles_analyzed_total"] == 1

def test_empty_input_creates_empty_graph(tmp_path):
    result = run_analysis([], lambda _: "{}", output_root=tmp_path)
    assert result["graph_metrics"]["nodes"] == 0
    assert result["graph_metrics"]["edges"] == 0
