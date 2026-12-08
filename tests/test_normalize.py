from gke.normalize import canonicalize_url, normalize_datetime, fingerprint

def test_canonicalize_removes_tracking():
    assert canonicalize_url("https://EXAMPLE.com/a/?utm_source=x&b=2#frag") == "https://example.com/a?b=2"

def test_datetime_normalizes_to_utc():
    assert normalize_datetime("2025-01-01T05:30:00+05:30") == "2025-01-01T00:00:00+00:00"

def test_fingerprint_stable():
    assert fingerprint("A title", "some text") == fingerprint("A title", "some text")
