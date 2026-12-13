from scripts.run_scheduled_analysis import completion_url


def test_completion_url_accepts_endpoint_base_and_openai_suffix():
    assert completion_url("https://abc.endpoints.huggingface.cloud") == "https://abc.endpoints.huggingface.cloud/v1/chat/completions"
    assert completion_url("https://abc.endpoints.huggingface.cloud/v1") == "https://abc.endpoints.huggingface.cloud/v1/chat/completions"
    assert completion_url("https://abc.endpoints.huggingface.cloud/v1/chat/completions") == "https://abc.endpoints.huggingface.cloud/v1/chat/completions"
