from gke import collectors

class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self.payload = payload or {}
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

def test_request_retries_rate_limit_then_succeeds(monkeypatch):
    responses = [FakeResponse(429, headers={"Retry-After": "1"}), FakeResponse(200)]
    calls = []
    monkeypatch.setattr(collectors.requests, "get", lambda *a, **k: calls.append(1) or responses.pop(0))
    sleeps = []
    monkeypatch.setattr(collectors.time, "sleep", lambda delay: sleeps.append(delay))
    result = collectors._request_with_retry("https://example.org", max_retries=2)
    assert result.status_code == 200
    assert len(calls) == 2
    assert sleeps == [1]

def test_request_stops_after_retry_budget(monkeypatch):
    responses = [FakeResponse(429), FakeResponse(429)]
    monkeypatch.setattr(collectors.requests, "get", lambda *a, **k: responses.pop(0))
    monkeypatch.setattr(collectors.time, "sleep", lambda delay: None)
    try:
        collectors._request_with_retry("https://example.org", max_retries=1, backoff_seconds=1)
    except RuntimeError as exc:
        assert "429" in str(exc)
    else:
        raise AssertionError("Expected exhausted retries to raise")
