import json
import re
from datetime import date

from .text import clean_article_text

ENTITY_TYPES = {"country", "person", "organization", "location", "commodity", "policy", "infrastructure", "other"}
EVENT_TYPES = {"diplomacy", "conflict", "election", "trade", "economic", "energy", "humanitarian", "legal", "other"}
PREDICATES = {"TRADES_WITH", "ALLIED_WITH", "SANCTIONED", "NEGOTIATES_WITH", "DEPENDS_ON",
              "LOCATED_IN", "MEMBER_OF", "SUPPORTS", "OPPOSES", "VISITED", "ANNOUNCED", "PARTICIPATED_IN"}

def _extract_json(text):
    if isinstance(text, dict):
        return text
    text = str(text or "").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        lines = text.splitlines()
        if lines and lines[-1].strip() == fence:
            lines = lines[1:-1]
        elif lines:
            lines = lines[1:]
        text = "\n".join(lines).strip()
    decoder = json.JSONDecoder()
    start = text.find("{")
    if start < 0:
        raise ValueError("Model response did not contain a JSON object")
    parsed, _ = decoder.raw_decode(text[start:])
    if not isinstance(parsed, dict):
        raise ValueError("Model response root must be a JSON object")
    return parsed

def _quote_is_grounded(quote, source_text, minimum=8):
    q = re.sub(r"\s+", " ", str(quote or "")).strip()
    haystack = re.sub(r"\s+", " ", str(source_text or "")).strip()
    return len(q) >= minimum and q.casefold() in haystack.casefold()

def validate_extraction(raw, article, minimum_quote_chars=8):
    """Validate model output against the exact article title/snippet; return safe normalized fields."""
    obj = _extract_json(raw)
    required_lists = ("entities", "events", "relationships", "uncertainties")
    missing = [key for key in required_lists if key not in obj]
    if missing:
        raise ValueError(f"Model JSON is missing required top-level keys: {missing}")
    invalid = [key for key in required_lists if not isinstance(obj[key], list)]
    if invalid:
        raise ValueError(f"Model JSON fields must be arrays: {invalid}")
    source_text = " ".join(part for part in (clean_article_text(article.get("title")), clean_article_text(article.get("summary"))) if part)
    entities, entity_names, rejected = [], set(), []
    entity_items = obj.get("entities", [])
    if not isinstance(entity_items, list):
        entity_items = []
        rejected.append("entities_not_list")
    for item in entity_items:
        if not isinstance(item, dict):
            rejected.append("entity_not_object")
            continue
        name = str(item.get("name") or "").strip()[:160]
        kind = str(item.get("type") or "other").lower().strip()
        quote = str(item.get("evidence_quote") or "").strip()
        if (not name or kind not in ENTITY_TYPES or name.casefold() not in source_text.casefold()
                or name.casefold() not in quote.casefold()
                or not _quote_is_grounded(quote, source_text, minimum_quote_chars)):
            rejected.append("entity_without_verbatim_support")
            continue
        aliases = item.get("aliases", [])
        if not isinstance(aliases, list):
            aliases = []
        aliases = sorted({str(x).strip()[:100] for x in aliases
                          if str(x).strip() and str(x).casefold() in source_text.casefold()})
        entities.append({"name": name, "type": kind, "aliases": aliases,
                         "description": str(item.get("description") or "")[:400],
                         "evidence_quote": quote})
        entity_names.add(name.casefold())

    events = []
    event_items = obj.get("events", [])
    if not isinstance(event_items, list):
        event_items = []
        rejected.append("events_not_list")
    for item in event_items:
        if not isinstance(item, dict):
            rejected.append("event_not_object")
            continue
        title = str(item.get("title") or "").strip()[:200]
        summary = str(item.get("summary") or "").strip()[:700]
        quote = str(item.get("evidence_quote") or "").strip()
        event_type = str(item.get("event_type") or "other").lower().strip()
        if (not title or not summary or event_type not in EVENT_TYPES
                or not _quote_is_grounded(quote, source_text, minimum_quote_chars)):
            rejected.append("event_without_verbatim_support")
            continue
        event_date = item.get("event_date")
        try:
            parsed_date = date.fromisoformat(str(event_date)).isoformat() if event_date else None
            event_date = parsed_date if parsed_date and parsed_date in source_text else None
        except ValueError:
            event_date = None
        location = str(item.get("location") or "").strip()[:160] or None
        if location and location.casefold() not in source_text.casefold():
            location = None
        actors = item.get("actors", [])
        if not isinstance(actors, list):
            actors = []
        actors = sorted({str(x).strip() for x in actors
                         if str(x).strip().casefold() in entity_names})
        events.append({"title": title, "event_type": event_type, "event_date": event_date,
                       "location": location,
                       "summary": summary, "actors": actors, "evidence_quote": quote})

    relationships = []
    relation_items = obj.get("relationships", [])
    if not isinstance(relation_items, list):
        relation_items = []
        rejected.append("relationships_not_list")
    for item in relation_items:
        if not isinstance(item, dict):
            rejected.append("relationship_not_object")
            continue
        subject = str(item.get("subject") or "").strip()
        target = str(item.get("object") or "").strip()
        predicate = str(item.get("predicate") or "").upper().strip()
        quote = str(item.get("evidence_quote") or "").strip()
        try:
            confidence = float(item.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0
        if (subject.casefold() not in entity_names or target.casefold() not in entity_names
                or predicate not in PREDICATES or not 0 <= confidence <= 1
                or subject.casefold() not in quote.casefold()
                or target.casefold() not in quote.casefold()
                or not _quote_is_grounded(quote, source_text, minimum_quote_chars)):
            rejected.append("relationship_without_verbatim_support")
            continue
        relationships.append({"subject": subject, "predicate": predicate, "object": target,
                              "confidence": confidence, "evidence_quote": quote})

    uncertainties = obj.get("uncertainties", [])
    if not isinstance(uncertainties, list):
        uncertainties = []
    return {
        "entities": entities, "events": events, "relationships": relationships,
        "uncertainties": [str(x).strip()[:300] for x in uncertainties if str(x).strip()][:20],
        "rejected_items": rejected,
    }
