from gke.collectors import _article

def test_article_normalization():
    article = _article("src", "Source", "https://example.org/story?utm_medium=x",
                       "Title", None, "Summary", "rss")
    assert article.title == "Title"
    assert article.canonical_url == "https://example.org/story"
    assert len(article.article_id) == 24



def test_collect_all_fetches_feeds_concurrently_and_preserves_round_robin(monkeypatch):
    from gke import collectors
    from gke.models import Article

    feeds = [
        {"id": "a", "name": "A", "url": "https://a.example/feed"},
        {"id": "b", "name": "B", "url": "https://b.example/feed"},
        {"id": "c", "name": "C", "url": "https://c.example/feed"},
    ]

    def fake_fetch(feed, *_args, **_kwargs):
        return [
            Article(
                article_id=f"{feed['id']}-{i}", title=f"{feed['id']} story {i}",
                source_id=feed["id"], source_name=feed["name"],
                url=f"https://{feed['id']}.example/{i}",
                canonical_url=f"https://{feed['id']}.example/{i}",
                published_at=f"2026-12-13T0{i}:00:00+00:00",
                collected_at="2026-12-13T12:00:00+00:00", summary="Summary",
                language="en", topics="", collection_method="rss",
                content_fingerprint=f"{feed['id']}-{i}",
            )
            for i in range(3)
        ]

    monkeypatch.setattr(collectors, "fetch_rss", fake_fetch)
    selected, errors = collectors.collect_all(
        {"rss": {"enabled": True, "feeds": feeds}, "gdelt": {"enabled": False}},
        {"collection": {"per_source_max": 3, "feed_fetch_workers": 3}},
        budget=6,
    )
    assert not errors
    assert [item.source_id for item in selected] == ["a", "b", "c", "a", "b", "c"]
