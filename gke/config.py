from pathlib import Path
import yaml


def load_yaml(path):
    with Path(path).open("r", encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def load_config(config_dir="config"):
    base = Path(config_dir)
    return {
        "settings": load_yaml(base / "settings.yaml"),
        "sources": load_yaml(base / "sources.yaml"),
        "topics": load_yaml(base / "topics.yaml"),
    }
