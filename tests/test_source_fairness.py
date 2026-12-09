from gke.collectors import _article, collect_all

def test_article_normalization():
    article = _article("src", "Source", "https://example.org/story?utm_medium=x",
                       "Title", None, "Summary", "rss")
    assert article.title == "Title"
    assert article.canonical_url == "https://example.org/story"
    assert len(article.article_id) == 24

def test_daily_budget_is_distributed_across_sources(monkeypatch):
    from gke import collectors

    def fake_fetch_rss(feed, *args, **kwargs):
        count = 5 if feed["id"] == "high-volume" else 1
        return [
            _article(feed["id"], feed["name"],
                     f"https://example.org/{feed['id']}/{i}",
                     f"{feed['name']} headline {i}",
                     f"2026-12-09T0{i}:00:00Z",
                     f"Summary for {feed['name']} story {i}", "rss")
            for i in range(count)
        ]

    monkeypatch.setattr(collectors, "fetch_rss", fake_fetch_rss)
    source_config = {
        "gdelt": {"enabled": False},
        "rss": {"enabled": True, "feeds": [
            {"id": "high-volume", "name": "High volume"},
            {"id": "regional-one", "name": "Regional one"},
            {"id": "regional-two", "name": "Regional two"},
        ]}
    }
    settings = {"collection": {"per_source_max": 20}}
    selected, errors = collect_all(source_config, settings, budget=3)

    assert not errors
    assert len(selected) == 3
    assert {article.source_id for article in selected} == {
        "high-volume", "regional-one", "regional-two"
    }
