from .normalize import clean_text

def classify_topics(title, summary, topic_config):
    text = clean_text(f"{title} {summary}").lower()
    found = []
    for key, definition in (topic_config.get("topics") or {}).items():
        if any(str(word).lower() in text for word in definition.get("keywords", [])):
            found.append(key)
    return sorted(set(found))
