from intelligence.prompts import build_extraction_prompt


def test_prompt_strips_html_and_includes_visible_article_text():
    prompt = build_extraction_prompt({
        "title": "Eritrea condemns UK's visa ban",
        "summary": "<p>Eritrea has condemned the UK's move to <b>suspend visas</b>.</p>",
        "source_name": "Test Source"
    })
    assert "<p>" not in prompt
    assert "<b>" not in prompt
    assert "Eritrea has condemned the UK's move to suspend visas" in prompt
    assert "every clearly reported action" in prompt



def test_retry_prompt_is_short_and_requests_explicit_facts():
    from intelligence.prompts import build_extraction_retry_prompt

    prompt = build_extraction_retry_prompt({
        "title": "IAEA Follow-up Mission Reviews Finland's Nuclear Safety Framework",
        "summary": ""
    })
    assert "Finland" in prompt
    assert "IAEA" in prompt
    assert "Return ONLY valid JSON" in prompt
    assert "uncertainty paragraph instead of extracting information" in prompt
