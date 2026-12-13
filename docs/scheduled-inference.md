# Scheduled Phase 2 inference endpoint setup

Google Colab's free runtime is interactive and cannot be treated as an always-on scheduler. The repository now supports scheduled Phase 2 through a dedicated Hugging Face Inference Endpoint.

1. Create a Hugging Face Inference Endpoint for `Qwen/Qwen3-1.7B` using its vLLM / OpenAI-compatible deployment recipe.
2. In endpoint autoscaling settings, enable **scale to zero** and set the minimum replicas to 0. Requests wake the endpoint; the first request may cold-start and return a temporary 502/503 while the model loads. The scheduled client retries those responses.
3. Create a Hugging Face token with permission to call the endpoint.
4. In GitHub, open **Settings → Secrets and variables → Actions → New repository secret**:
   - `GKE_HF_ENDPOINT_URL`: endpoint base URL, e.g. `https://<name>.<region>.endpoints.huggingface.cloud`.
   - `GKE_HF_TOKEN`: Hugging Face token.
5. Optionally add repository Actions variables:
   - `GKE_ANALYSIS_MAX_ARTICLES`: default 80 (maximum 100).
   - `GKE_ANALYSIS_WORKERS`: default 2 (maximum 4).
   - `GKE_HF_MODEL_ID`: default `Qwen/Qwen3-1.7B`.
6. Check the **Scheduled Phase 2 analysis** workflow. It runs every six hours, staggered approximately 30 minutes after the scheduled collection cycle. It can also be started manually from GitHub Actions.

**Cost:** dedicated endpoints charge while replicas are running. Scaling to zero avoids idle replica charges but introduces cold-start latency. Check the selected instance's current price before creating/enabling the endpoint. The repository intentionally does not provision a paid endpoint automatically.

Until both secrets are configured, the scheduled workflow logs a notice and skips inference. News ingestion continues normally, and the Colab notebook remains available for manual GPU runs.


## Recommended model-catalog deployment

Hugging Face currently lists Qwen3-1.7B as a model with an officially supported Inference Endpoints catalog recipe. Select the model from that catalog rather than configuring a generic model manually, and choose the OpenAI-compatible vLLM engine so the scheduled runner can call `/v1/chat/completions`. The current creation page displays a CPU option and an NVIDIA L4 option; L4 is faster but costs more. Treat the price shown during deployment as authoritative because prices can change.

Enable automatic scale-to-zero and minimum replicas 0. Hugging Face documents that endpoints at zero replicas are not billed while idle, but the next request incurs a cold start. The runner has retries for transient 429/502/503/504 responses.


## RSS source-health follow-up

The first post-Phase-3 source-health scan found the configured NATO legacy RSS URL returned HTTP 404 and the U.S. State Department RSS URL returned HTTP 403. Those two entries have been replaced with the European Central Bank press-release feed (`https://www.ecb.europa.eu/rss/press.html`) and the White House Briefings & Statements feed (`https://www.whitehouse.gov/briefings-statements/feed/`). The source-health HTTP timeout is now 30 seconds to reduce false failures on slower services such as ReliefWeb. This does not guarantee ReliefWeb will respond; the next live source-health report will confirm.
