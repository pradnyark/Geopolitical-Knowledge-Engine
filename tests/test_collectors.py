from gke.collectors import _article

def test_article_normalization():
    article = _article("src", "Source", "https://example.org/story?utm_medium=x",
                       "Title", None, "Summary", "rss")
    assert article.title == "Title"
    assert article.canonical_url == "https://example.org/story"
    assert len(article.article_id) == 24
