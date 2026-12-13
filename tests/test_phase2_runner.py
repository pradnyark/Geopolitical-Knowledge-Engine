import json

from intelligence.runner import run_analysis


def _article(article_id, published_at):
    return {
        "article_id": article_id,
        "source_id": "test",
        "source_name": "Test Source",
        "url": f"https://example.org/{article_id}",
        "published_at": published_at,
        "title": "India and Japan signed a new trade agreement",
        "summary": "Officials announced the agreement in New Delhi."
    }


def test_runner_is_incremental_and_builds_graph(tmp_path):
    quote = "India and Japan signed a new trade agreement"
    article = _article("article-0001", "2026-12-08T10:00:00+00:00")
    payload = {
        "entities": [
            {"name": "India", "type": "country", "aliases": [], "description": "Country", "evidence_quote": quote},
            {"name": "Japan", "type": "country", "aliases": [], "description": "Country", "evidence_quote": quote}
        ],
        "events": [{
            "title": "India-Japan trade agreement", "event_type": "trade",
            "event_date": None, "location": "New Delhi",
            "summary": "India and Japan signed a trade agreement.",
            "actors": ["India", "Japan"], "evidence_quote": quote
        }],
        "relationships": [{
            "subject": "India", "predicate": "TRADES_WITH", "object": "Japan",
            "confidence": 0.8, "evidence_quote": quote
        }],
        "uncertainties": []
    }

    result = run_analysis(
        [article], lambda _prompt: json.dumps(payload),
        output_root=tmp_path, max_articles=1
    )
    assert result["articles_processed_this_run"] == 1
    assert result["articles_attempted_this_run"] == 1
    assert result["run_status"] == "completed"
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
    assert result["run_status"] == "completed"


def test_runner_prioritizes_newest_articles(tmp_path):
    articles = [
        _article("older", "2026-12-08T10:00:00+00:00"),
        _article("newest", "2026-12-10T08:00:00+00:00"),
    ]
    prompts = []

    def fake_generate(prompt):
        prompts.append(prompt)
        return json.dumps({"entities": [], "events": [], "relationships": [], "uncertainties": []})

    result = run_analysis(articles, fake_generate, output_root=tmp_path, max_articles=1)
    assert len(prompts) == 1
    assert '"published_at": "2026-12-10T08:00:00+00:00"' in prompts[0]
    assert result["newest_selected_published_at"] == "2026-12-10T08:00:00+00:00"
    assert result["pending_articles"] == 1


def test_failure_report_includes_exception_type_and_traceback(tmp_path):
    article = _article("failure", "2026-12-10T08:00:00+00:00")

    def broken_generate(_prompt):
        raise StopIteration()

    result = run_analysis([article], broken_generate, output_root=tmp_path, max_articles=1)
    failure = result["failures"][0]
    assert result["run_status"] == "failed"
    assert failure["error_type"] == "StopIteration"
    assert "StopIteration" in failure["error"]
    assert failure["traceback"]
    assert result["articles_attempted_this_run"] == 1


def test_empty_generation_response_is_reported_clearly(tmp_path):
    article = _article("empty-response", "2026-12-10T08:00:00+00:00")
    result = run_analysis([article], lambda _prompt: "  ", output_root=tmp_path, max_articles=1)
    assert result["run_status"] == "failed"
    assert "empty response" in result["failures"][0]["error"].lower()



def test_load_articles_from_parquet_sorts_utc_instants_and_falls_back_to_collected_at(tmp_path):
    import pandas as pd
    from intelligence.runner import load_articles_from_parquet

    pd.DataFrame([
        {
            "article_id": "utc-07",
            "published_at": "2026-12-10T07:00:00+00:00",
            "collected_at": "2026-12-10T07:05:00+00:00"
        },
        {
            "article_id": "utc-08-offset",
            "published_at": "2026-12-10T10:00:00+02:00",
            "collected_at": "2026-12-10T10:05:00+02:00"
        },
        {
            "article_id": "missing-published",
            "published_at": None,
            "collected_at": "2026-12-10T09:00:00+00:00"
        }
    ]).to_parquet(tmp_path / "articles.parquet", index=False)

    articles = load_articles_from_parquet(tmp_path)
    assert [article["article_id"] for article in articles] == [
        "missing-published", "utc-08-offset", "utc-07"
    ]
    assert articles[0]["published_at"] is None



def test_all_failed_run_preserves_existing_nonempty_graph(tmp_path):
    import json

    graph_dir = tmp_path / "data/graph"
    graph_dir.mkdir(parents=True)
    existing_graph = {
        "schema_version": "1.0",
        "nodes": [{"id": "ent_existing", "label": "India", "type": "country"}],
        "edges": [],
        "metrics": {
            "nodes": 1, "edges": 0, "connected_components": 1,
            "isolated_nodes": 1, "average_degree": 0, "maximum_degree": 0,
            "density": 0, "nodes_by_type": {"country": 1}, "edges_by_predicate": {}
        }
    }
    graph_path = graph_dir / "graph.json"
    graph_path.write_text(json.dumps(existing_graph), encoding="utf-8")

    article = _article("all-failed", "2026-12-10T08:00:00+00:00")
    def broken_generate(_prompt):
        raise RuntimeError("model unavailable")

    result = run_analysis([article], broken_generate, output_root=tmp_path, max_articles=1)
    saved_graph = json.loads(graph_path.read_text(encoding="utf-8"))
    assert result["run_status"] == "failed"
    assert saved_graph["nodes"][0]["label"] == "India"
    assert saved_graph["metrics"]["nodes"] == 1



def test_empty_extraction_for_substantive_article_is_failure_and_is_retried(tmp_path):
    article = _article("empty-substantive", "2026-12-10T08:00:00+00:00")
    article["summary"] = (
        "The government of Japan announced a new export restriction after talks "
        "with officials from India. The policy will affect several sectors."
    )
    empty = json.dumps({
        "entities": [], "events": [], "relationships": [],
        "uncertainties": ["Not enough information."]
    })

    first = run_analysis([article], lambda _prompt: empty, output_root=tmp_path, max_articles=1)
    assert first["run_status"] == "failed"
    assert first["articles_processed_this_run"] == 0
    assert "zero supported entities" in first["failures"][0]["error"].lower()

    quote = "The government of Japan announced a new export restriction"
    supported = {
        "entities": [
            {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
            {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": "officials from India"}
        ],
        "events": [{
            "title": "Japan announces an export restriction", "event_type": "trade",
            "event_date": None, "location": None, "summary": "Japan announced a new export restriction.",
            "actors": ["Japan"], "evidence_quote": quote
        }],
        "relationships": [],
        "uncertainties": []
    }
    second = run_analysis(
        [article], lambda _prompt: json.dumps(supported),
        output_root=tmp_path, max_articles=1
    )
    assert second["articles_attempted_this_run"] == 1
    assert second["articles_processed_this_run"] == 1
    assert second["graph_metrics"]["nodes"] >= 2


def test_stale_empty_analysis_record_is_reprocessed(tmp_path):
    import json

    article = _article("stale-empty", "2026-12-10T08:00:00+00:00")
    article["summary"] = "Japan announced a new trade policy affecting India and regional suppliers."
    articles_dir = tmp_path / "data/intelligence/articles"
    articles_dir.mkdir(parents=True)
    (articles_dir / "stale-empty.json").write_text(json.dumps({
        "article_id": "stale-empty",
        "extraction": {"entities": [], "events": [], "relationships": [], "uncertainties": ["No facts"]}
    }), encoding="utf-8")
    quote = "Japan announced a new trade policy affecting India"
    payload = {
        "entities": [
            {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
            {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": quote}
        ],
        "events": [{
            "title": "Japan announces trade policy", "event_type": "trade", "event_date": None,
            "location": None, "summary": "Japan announced a trade policy.", "actors": ["Japan", "India"],
            "evidence_quote": quote
        }],
        "relationships": [], "uncertainties": []
    }
    result = run_analysis([article], lambda _prompt: json.dumps(payload), output_root=tmp_path, max_articles=1)
    saved = json.loads((articles_dir / "stale-empty.json").read_text(encoding="utf-8"))
    assert result["articles_attempted_this_run"] == 1
    assert saved["extractor_version"] == "qwen3-high-recall-v2"



def test_failed_reprocessing_does_not_rebuild_graph_from_stale_empty_records(tmp_path):
    import json

    articles_dir = tmp_path / "data/intelligence/articles"
    articles_dir.mkdir(parents=True)
    (articles_dir / "old-empty.json").write_text(json.dumps({
        "article_id": "old-empty",
        "extraction": {"entities": [], "events": [], "relationships": [], "uncertainties": []}
    }), encoding="utf-8")

    graph_dir = tmp_path / "data/graph"
    graph_dir.mkdir(parents=True)
    prior = {
        "schema_version": "1.0",
        "nodes": [{"id": "prior", "label": "Prior node", "type": "country"}],
        "edges": [],
        "metrics": {
            "nodes": 1, "edges": 0, "connected_components": 1,
            "isolated_nodes": 1, "average_degree": 0, "maximum_degree": 0,
            "density": 0, "nodes_by_type": {"country": 1}, "edges_by_predicate": {}
        }
    }
    graph_path = graph_dir / "graph.json"
    graph_path.write_text(json.dumps(prior), encoding="utf-8")

    article = _article("old-empty", "2026-12-10T08:00:00+00:00")
    article["summary"] = "The government of Japan announced a new international trade policy affecting regional suppliers."
    result = run_analysis(
        [article],
        lambda _prompt: json.dumps({
            "entities": [], "events": [], "relationships": [],
            "uncertainties": ["No information"]
        }),
        output_root=tmp_path,
        max_articles=1
    )
    saved_graph = json.loads(graph_path.read_text(encoding="utf-8"))
    assert result["articles_processed_this_run"] == 0
    assert result["articles_failed_this_run"] == 1
    assert saved_graph["nodes"][0]["label"] == "Prior node"



def test_targeted_retry_recovers_from_initial_empty_extraction(tmp_path):
    article = _article("retry-success", "2026-12-10T08:00:00+00:00")
    article["summary"] = "Officials announced the agreement in New Delhi and described arrangements for implementation across both countries."
    calls = []
    empty = json.dumps({
        "entities": [], "events": [], "relationships": [],
        "uncertainties": ["The first prompt was overly cautious."]
    })
    quote = "India and Japan signed a new trade agreement"
    supported = json.dumps({
        "entities": [
            {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
            {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote}
        ],
        "events": [{
            "title": "India and Japan sign trade agreement", "event_type": "trade",
            "event_date": None, "location": None,
            "summary": "India and Japan signed a new trade agreement.",
            "actors": ["India", "Japan"], "evidence_quote": quote
        }],
        "relationships": [], "uncertainties": []
    })

    def generate(prompt):
        calls.append(prompt)
        return empty if len(calls) == 1 else supported

    result = run_analysis([article], generate, output_root=tmp_path, max_articles=1)
    assert len(calls) == 2
    assert "Return ONLY valid JSON" in calls[1]
    assert result["articles_processed_this_run"] == 1
    assert result["articles_failed_this_run"] == 0
    assert result["graph_metrics"]["nodes"] == 3


def test_empty_retry_failure_report_keeps_both_raw_previews(tmp_path):
    article = _article("retry-fails", "2026-12-10T08:00:00+00:00")
    article["summary"] = "The government of Japan announced a new policy after discussions with officials from India."
    empty = json.dumps({
        "entities": [], "events": [], "relationships": [],
        "uncertainties": ["No facts."]
    })
    result = run_analysis(
        [article], lambda _prompt: empty,
        output_root=tmp_path, max_articles=1
    )
    failure = result["failures"][0]
    assert result["run_status"] == "failed"
    assert len(failure["raw_response_previews"]) == 2
    assert "entities" in failure["raw_response_previews"][0]
    assert "entities" in failure["raw_response_previews"][1]



def test_analysis_priority_ranks_geopolitical_topic_articles_first():
    from intelligence.runner import _analysis_priority

    base = _article("topic", "2026-12-13T10:00:00+00:00")
    unrelated = {**base, "title": "Internet-famous monkey visits a zoo", "topics": ""}
    diplomatic = {
        **base, "title": "Foreign ministers agree to a security framework",
        "topics": "diplomacy,conflict_security"
    }
    assert _analysis_priority(diplomatic) > _analysis_priority(unrelated)


def test_analysis_run_writes_immutable_run_snapshot(tmp_path):
    article = _article("run-history", "2026-12-10T08:00:00+00:00")
    quote = "India and Japan signed a new trade agreement"
    payload = {
        "entities": [
            {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
            {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote}
        ],
        "events": [{
            "title": "India-Japan agreement", "event_type": "trade", "event_date": None,
            "location": None, "summary": "India and Japan signed an agreement.",
            "actors": ["India", "Japan"], "evidence_quote": quote
        }],
        "relationships": [], "uncertainties": []
    }
    result = run_analysis(
        [article], lambda _prompt: json.dumps(payload),
        output_root=tmp_path, max_articles=1
    )
    history = list((tmp_path / "reports/analysis/runs").glob("*.json"))
    assert len(history) == 1
    saved = json.loads(history[0].read_text(encoding="utf-8"))
    assert saved["run_at_utc"] == result["run_at_utc"]


def test_event_corroboration_counts_distinct_sources(tmp_path):
    from intelligence.runner import rebuild_graph

    quote = "India and Japan signed a new trade agreement"
    analyses = []
    for article_id, source_id, source_name, published_at in [
        ("a1", "source-a", "Source A", "2026-12-10T08:00:00+00:00"),
        ("a2", "source-b", "Source B", "2026-12-10T09:00:00+00:00"),
    ]:
        analyses.append({
            "article_id": article_id, "source_id": source_id, "source_name": source_name,
            "url": f"https://example.org/{article_id}", "published_at": published_at,
            "extraction": {
                "entities": [
                    {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
                    {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote}
                ],
                "events": [{
                    "title": "India-Japan trade agreement", "event_type": "trade",
                    "event_date": None, "location": None,
                    "summary": "The countries signed a trade agreement.",
                    "actors": ["India", "Japan"], "evidence_quote": quote
                }],
                "relationships": [], "uncertainties": []
            }
        })
    graph = rebuild_graph(analyses, tmp_path)
    event_nodes = [node for node in graph["nodes"] if node["type"] == "event"]
    assert len(event_nodes) == 1
    assert event_nodes[0]["source_count"] == 2
    assert event_nodes[0]["source_names"] == ["Source A", "Source B"]
    assert event_nodes[0]["first_reported_at"] == "2026-12-10T08:00:00+00:00"
