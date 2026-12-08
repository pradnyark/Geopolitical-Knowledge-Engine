import hashlib
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from dateutil import parser as date_parser
from datetime import timezone

TRACKING_KEYS = {"fbclid", "gclid", "mc_cid", "mc_eid"}

def clean_text(value):
    return re.sub(r"\\s+", " ", str(value or "")).strip()

def canonicalize_url(url):
    url = clean_text(url)
    if not url:
        return ""
    try:
        p = urlsplit(url)
        if not p.scheme or not p.netloc:
            return url
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in TRACKING_KEYS]
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", urlencode(query), ""))
    except ValueError:
        return url

def normalize_datetime(value):
    if not value:
        return None
    try:
        dt = date_parser.parse(str(value))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (ValueError, TypeError, OverflowError):
        return None

def fingerprint(title, summary):
    text = clean_text(f"{title} {summary}").lower()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def stable_id(source_id, canonical_url, fp):
    raw = f"{source_id}|{canonical_url}|{fp}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
