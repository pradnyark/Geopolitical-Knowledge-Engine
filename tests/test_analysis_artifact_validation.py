from scripts.validate_analysis_artifacts import validate_run_summary


def test_legacy_run_reports_remain_backward_compatible():
    assert validate_run_summary({
        "date_utc": "2026-12-09",
        "articles_processed_this_run": 0,
        "articles_failed_this_run": 25,
        "failures": [{"article_id": "old", "error": ""}]
    }) == []


def test_validation_rejects_run_where_every_article_failed():
    problems = validate_run_summary({
        "schema_version": 2,
        "run_status": "failed",
        "articles_attempted_this_run": 25,
        "articles_processed_this_run": 0,
        "articles_failed_this_run": 25,
        "failures": [{
            "article_id": "bad",
            "error_type": "RuntimeError",
            "error": "RuntimeError: model returned empty output"
        }]
    })
    assert any("every attempted article failed" in item for item in problems)


def test_validation_requires_failure_diagnostics():
    problems = validate_run_summary({
        "schema_version": 2,
        "run_status": "completed_with_errors",
        "articles_attempted_this_run": 2,
        "articles_processed_this_run": 1,
        "articles_failed_this_run": 1,
        "failures": [{"article_id": "bad", "error": ""}]
    })
    assert any("no diagnostic" in item for item in problems)


def test_validation_accepts_successful_run():
    assert validate_run_summary({
        "schema_version": 2,
        "run_status": "completed",
        "articles_attempted_this_run": 2,
        "articles_processed_this_run": 2,
        "articles_failed_this_run": 0,
        "failures": []
    }) == []
