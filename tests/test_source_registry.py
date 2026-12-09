from pathlib import Path
import yaml

def test_rss_source_registry_has_unique_complete_entries():
    config = yaml.safe_load(Path("config/sources.yaml").read_text(encoding="utf-8"))
    feeds = config["rss"]["feeds"]
    ids = [feed["id"] for feed in feeds]
    assert len(feeds) >= 10
    assert len(ids) == len(set(ids))
    assert all(feed.get("name") and feed.get("url") for feed in feeds)
    assert all(feed.get("region") and feed.get("source_class") for feed in feeds)
