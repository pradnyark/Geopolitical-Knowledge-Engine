import json
from intelligence.validation import validate_extraction

ARTICLE = {
    "title": "India and Japan signed a new trade agreement",
    "summary": "The agreement was announced by officials in New Delhi."
}

def test_accepts_verbatim_supported_entities_events_and_relationships():
    quote = "India and Japan signed a new trade agreement"
    payload = {
        "entities": [
            {"name": "India", "type": "country", "aliases": [], "description": "", "evidence_quote": quote},
            {"name": "Japan", "type": "country", "aliases": [], "description": "", "evidence_quote": quote}
        ],
        "events": [{
            "title": "India-Japan trade agreement",
            "event_type": "trade",
            "event_date": "2026-12-08",
            "location": None,
            "summary": "India and Japan signed a trade agreement.",
            "actors": ["India", "Japan"],
            "evidence_quote": quote
        }],
        "relationships": [{
            "subject": "India", "predicate": "TRADES_WITH", "object": "Japan",
            "confidence": 0.7, "evidence_quote": quote
        }],
        "uncertainties": []
    }
    result = validate_extraction(json.dumps(payload), ARTICLE)
    assert len(result["entities"]) == 2
    assert len(result["events"]) == 1
    assert len(result["relationships"]) == 1
    assert result["events"][0]["actors"] == ["India", "Japan"]

def test_rejects_hallucinated_or_unanchored_items():
    payload = {
        "entities": [
            {"name": "China", "type": "country", "aliases": [], "description": "", "evidence_quote": "India and Japan signed"}
        ],
        "events": [{
            "title": "Unrelated event", "event_type": "conflict", "event_date": None,
            "location": None, "summary": "Unsupported assertion", "actors": [],
            "evidence_quote": "This phrase is not in the article"
        }],
        "relationships": [],
        "uncertainties": []
    }
    result = validate_extraction(payload, ARTICLE)
    assert result["entities"] == []
    assert result["events"] == []
    assert result["rejected_items"]

def test_strips_model_thinking_and_json_fences():
    from intelligence.validation import _extract_json
    assert _extract_json("<think>private reasoning</think>\n" + chr(96)*3 + "json\n{}\n" + chr(96)*3) == {}



def test_rejects_model_json_missing_required_arrays():
    import pytest

    with pytest.raises(ValueError, match="missing required top-level keys"):
        validate_extraction("{}", ARTICLE)



def test_html_summary_is_cleaned_before_evidence_matching():
    article = {
        "title": "Eritrea condemns UK's visa ban",
        "summary": "<p>Eritrea has condemned the UK's move to <b>suspend visas</b>.</p>"
    }
    quote = "Eritrea has condemned the UK's move to suspend visas"
    payload = {
        "entities": [{
            "name": "Eritrea", "type": "country", "aliases": [],
            "description": "", "evidence_quote": quote
        }],
        "events": [{
            "title": "Eritrea condemns UK's visa ban", "event_type": "diplomacy",
            "event_date": None, "location": None,
            "summary": "Eritrea condemned the UK's visa decision.",
            "actors": ["Eritrea"], "evidence_quote": quote
        }],
        "relationships": [], "uncertainties": []
    }
    result = validate_extraction(payload, article)
    assert len(result["entities"]) == 1
    assert len(result["events"]) == 1



def test_artifact_validator_unescapes_feed_html_entities_before_quote_matching():
    from scripts.validate_analysis_artifacts import normalized
    from intelligence.text import clean_article_text

    record = {
        "title": "Four killed in drone attack on coastguard HQ in Yemen's Aden",
        "summary": "Yemen&#039;s army says the Houthis attacked Aden&#039;s al-Tawahi district."
    }
    source_text = normalized(
        clean_article_text(record["title"]) + " " + clean_article_text(record["summary"])
    )
    quote = "Yemen's army says the Houthis attacked Aden's al-Tawahi district"
    assert quote.casefold() in source_text
