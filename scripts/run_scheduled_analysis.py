#!/usr/bin/env python3
"""Run Phase 2 against a Hugging Face Inference Endpoint from GitHub Actions.

A dedicated endpoint is required. Configure scale-to-zero to avoid paying for
an idle replica; the first request after idle may incur a cold-start delay.
"""
import os
import time

import requests

from intelligence.runner import load_articles_from_parquet, run_analysis


RETRYABLE_STATUS = {429, 502, 503, 504}


def completion_url(endpoint_url):
    endpoint = endpoint_url.strip().rstrip("/")
    if not endpoint:
        raise ValueError("GKE_HF_ENDPOINT_URL is empty")
    if endpoint.endswith("/v1/chat/completions"):
        return endpoint
    if endpoint.endswith("/v1"):
        return endpoint + "/chat/completions"
    return endpoint + "/v1/chat/completions"


def build_endpoint_generator(endpoint_url, token, model_id):
    url = completion_url(endpoint_url)

    def generate(prompt):
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": "/no_think\n" + prompt}],
            "max_tokens": 1400,
            "temperature": 0.2,
            "top_p": 0.8,
            "stream": False,
        }
        last_error = None
        for attempt in range(6):
            try:
                response = requests.post(
                    url,
                    headers={
                        "Authorization": "Bearer " + token,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=(20, 300),
                )
                if response.status_code in RETRYABLE_STATUS and attempt < 5:
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = min(90, max(5, int(retry_after)))
                    except (TypeError, ValueError):
                        delay = min(90, 10 * (2 ** attempt))
                    print(
                        f"Endpoint returned HTTP {response.status_code}; "
                        f"retrying after {delay}s (attempt {attempt + 1}/6).",
                        flush=True,
                    )
                    time.sleep(delay)
                    continue
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                if isinstance(content, list):
                    content = "".join(
                        item.get("text", "") if isinstance(item, dict) else str(item)
                        for item in content
                    )
                content = str(content or "").strip()
                if not content:
                    raise RuntimeError("Inference Endpoint returned an empty assistant message.")
                return content
            except requests.RequestException as exc:
                last_error = exc
                if attempt >= 5:
                    break
                delay = min(90, 10 * (2 ** attempt))
                print(
                    f"Endpoint request failed ({type(exc).__name__}); retrying after {delay}s.",
                    flush=True,
                )
                time.sleep(delay)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise RuntimeError(
                    f"Unexpected Inference Endpoint response: {type(exc).__name__}: {exc}"
                ) from exc
        raise RuntimeError(f"Inference Endpoint unavailable after 6 attempts: {last_error}")

    return generate


def main():
    endpoint = os.environ.get("GKE_HF_ENDPOINT_URL", "").strip()
    token = os.environ.get("GKE_HF_TOKEN", "").strip()
    if not endpoint or not token:
        print(
            "Skipping scheduled analysis: set GKE_HF_ENDPOINT_URL and GKE_HF_TOKEN "
            "in repository Actions secrets.",
            flush=True,
        )
        return 0

    model_id = os.environ.get("GKE_HF_MODEL_ID", "Qwen/Qwen3-1.7B")
    max_articles = max(1, min(100, int(os.environ.get("GKE_ANALYSIS_MAX_ARTICLES", "80"))))
    workers = max(1, min(4, int(os.environ.get("GKE_ANALYSIS_WORKERS", "2"))))
    articles = load_articles_from_parquet("data/processed")
    print(f"Archive articles loaded: {len(articles)}", flush=True)
    print(
        f"Scheduled inference model={model_id}; article cap={max_articles}; workers={workers}",
        flush=True,
    )
    generate = build_endpoint_generator(endpoint, token, model_id)
    result = run_analysis(
        articles,
        generate,
        output_root=".",
        max_articles=max_articles,
        model_id=model_id,
        max_workers=workers,
    )
    print(
        "Phase 2 run: "
        f"status={result['run_status']}, attempted={result['articles_attempted_this_run']}, "
        f"processed={result['articles_processed_this_run']}, failed={result['articles_failed_this_run']}, "
        f"pending={result['pending_articles']}, nodes={result['graph_metrics']['nodes']}, "
        f"edges={result['graph_metrics']['edges']}",
        flush=True,
    )
    return 0 if result["run_status"] != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
