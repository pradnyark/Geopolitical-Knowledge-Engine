from scripts.check_source_health import check_feed, latest_entry_time


class FakeResponse:
    def __init__(self, status_code, content):
        self.status_code = status_code
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_health_checker_marks_recent_valid_rss_healthy(monkeypatch):
    from datetime import datetime, timezone
    from email.utils import format_datetime

    recent_date = format_datetime(datetime.now(timezone.utc))
    rss = f"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Test</title>
    <item><title>Test headline</title><link>https://example.org/1</link>
    <pubDate>{recent_date}</pubDate></item>
    </channel></rss>""".encode("utf-8")
    monkeypatch.setattr(
        "scripts.check_source_health.requests.get",
        lambda *args, **kwargs: FakeResponse(200, rss)
    )
    result = check_feed({"id": "test", "name": "Test", "url": "https://example.org/rss"})
    assert result["status"] == "healthy"
    assert result["article_count"] == 1
    assert result["http_status"] == 200
    assert result["age_hours"] >= 0


def test_health_checker_marks_stale_feed_degraded(monkeypatch):
    rss = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>Test</title>
    <item><title>Old headline</title><link>https://example.org/old</link>
    <pubDate>Wed, 01 Jan 2020 10:00:00 GMT</pubDate></item>
    </channel></rss>"""
    monkeypatch.setattr(
        "scripts.check_source_health.requests.get",
        lambda *args, **kwargs: FakeResponse(200, rss)
    )
    result = check_feed({"id": "stale", "url": "https://example.org/rss"}, freshness_hours=96)
    assert result["status"] == "degraded"
    assert "hours old" in result["error"]


def test_health_checker_marks_http_failure_failed(monkeypatch):
    monkeypatch.setattr(
        "scripts.check_source_health.requests.get",
        lambda *args, **kwargs: FakeResponse(503, b"")
    )
    result = check_feed({"id": "bad", "name": "Broken", "url": "https://example.org/rss"})
    assert result["status"] == "failed"
    assert "503" in result["error"]


def test_latest_entry_time_uses_newest_entry_not_feed_order():
    from email.utils import parsedate
    older = parsedate("Wed, 09 Dec 2026 10:00:00 GMT")
    newer = parsedate("Wed, 09 Dec 2026 12:00:00 GMT")
    result = latest_entry_time([
        {"published_parsed": older},
        {"published_parsed": newer}
    ])
    assert result.startswith("2026-12-09T12:00:00")
