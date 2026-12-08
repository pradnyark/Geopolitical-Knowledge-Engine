from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Article:
    article_id: str
    title: str
    source_id: str
    source_name: str
    url: str
    canonical_url: str
    published_at: Optional[str]
    collected_at: str
    summary: str
    language: str
    topics: str
    collection_method: str
    content_fingerprint: str

    def to_dict(self):
        return asdict(self)


def utc_now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
