# Phase 3 roadmap and implementation

## Goal

Move from periodic collection plus manual extraction toward a faster, continuously refreshed, event-centric geopolitical intelligence system. Phase 3 remains evidence-first: it does not generate forecasts or infer unsupported causal claims.

## Delivered in this implementation

- Six-hourly RSS ingestion with a larger 60–80 item per-run budget.
- Expanded coverage across conflict research (International Crisis Group), international broadcasting (France 24), central banking (European Central Bank) and primary government statements (White House).
- Concurrent feed fetching with deterministic round-robin source allocation.
- Article relevance prioritization so geopolitical stories enter the LLM queue ahead of incidental general-news items.
- Endpoint-backed scheduled Phase 2 execution, with concurrency capped at four workers and retries for cold starts / temporary capacity errors.
- Per-run immutable reports while retaining a daily latest report for the dashboard.
- Cached dashboard archive and graph reads.
- Operator-configurable model, endpoint, batch size and concurrency using GitHub Actions secrets/variables.

## Scheduling and cost model

GitHub Actions runs ingestion every six hours and starts Phase 2 on a separate six-hour schedule staggered approximately 30 minutes later. This avoids running inference twice for the same collection cycle. The automation intentionally skips inference until `GKE_HF_ENDPOINT_URL` and `GKE_HF_TOKEN` are configured.

Qwen3-1.7B has a supported Hugging Face Inference Endpoints model-catalog recipe. A dedicated Inference Endpoint is required for unattended hosted inference. Enable scale-to-zero on the endpoint so idle time does not accrue replica charges; cold starts are retried by the scheduled runner. Review the selected instance price before enabling this secret. The repository does not create or start a paid endpoint on your behalf.

## Follow-on Phase 3 work

1. Event resolution: merge same-event reporting across publishers using date, actors, place and semantic similarity; retain competing descriptions rather than flattening conflicting reports.
2. Corroboration: show how many independent source classes support each event and identify single-source claims.
3. Timeline and geography: structured event dates, actor roles, locations and source provenance with temporal and regional filters.
4. Quality evaluation: maintain a human-reviewed article set and measure evidence precision, entity recall, event recall and relation precision on every prompt/model change.
5. Resilience and operations: retry queues, dead-letter reporting, provider latency/cost metrics and scheduled-source freshness alerts.

## Success measures

- At least four ingestion cycles per day with archive growth and source-level coverage visible.
- Each scheduled inference cycle records attempted, processed, failed, pending and model throughput metrics.
- No extracted fact enters the graph without verbatim source evidence.
- Event pages show publisher links and source-count breakdowns.
- Endpoint replicas return to zero between inference windows where supported.
