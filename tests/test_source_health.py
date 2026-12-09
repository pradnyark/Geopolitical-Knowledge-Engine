from scripts.check_source_health import check_feed

class FakeResponse:
    def __init__(self, status_code, content):
        self.status_code = status_code
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

def test_health_checker_marks_valid_rss_healthy(monkeypatch):
    rss = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Test</title>
    <item><title>Test headline</title><link>https://example.org/1</link>
    <pubDate>Wed, 09 Dec 2026 10:00:00 GMT</pubDate></item>
    </channel></rss>"""
    monkeypatch.setattr("scripts.check_source_health.requests.get",
                        lambda *args, **kwargs: FakeResponse(200, rss))
    result = check_feed({"id": "test", "name": "Test", "url": "https://example.org/rss"})
    assert result["status"] == "healthy"
    assert result["article_count"] == 1
    assert result["http_status"] == 200

def test_health_checker_marks_http_failure_failed(monkeypatch):
    monkeypatch.setattr("scripts.check_source_health.requests.get",
                        lambda *args, **kwargs: FakeResponse(503, b""))
    result = check_feed({"id": "bad", "name": "Broken", "url": "https://example.org/rss"})
    assert result["status"] == "failed"
    assert "503" in result["error"]
