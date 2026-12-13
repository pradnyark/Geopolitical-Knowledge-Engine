# Geopolitical Knowledge Engine

Phase 1 foundation for an evidence-first, open-source geopolitical news ingestion and research platform.

## Phase 1

- Collect public reporting from configured RSS feeds and the GDELT DOC API.
- Normalize URLs and timestamps; deduplicate records.
- Apply transparent keyword-based triage topics.
- Store article metadata and short source-provided snippets in DuckDB and partitioned Parquet.
- Publish daily JSON and Markdown ingestion reports.
- Explore collected data through a Streamlit dashboard.
- Run ingestion and tests with GitHub Actions.

This phase does not yet perform LLM analysis, infer event relationships, or forecast outcomes. It establishes repeatable source collection and provenance first.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
pip install -e .
pytest -q
python -m gke.cli run
streamlit run dashboard/app.py
```

No API credentials are needed for Phase 1. Phase 3 targets 60–80 candidate records per six-hour collection cycle (four cycles per day); feed results are deduplicated and distributed round-robin by publisher.

## Data and source policy

The project stores URLs, publisher/source identifiers, publication dates, collection timestamps, titles, and brief source-provided descriptions where supplied. It does not download or republish full article bodies. Source terms, copyright, attribution, API limits, and takedown requests must be respected. RSS access does not automatically grant permission to republish full text.

GDELT is an optional discovery source, not a complete or authoritative archive. It is currently disabled in `config/sources.yaml` after repeated HTTP 429 responses from its DOC API. RSS is the active ingestion path; re-enable GDELT only after confirming the rate limit has cleared.

## Configuration

- `config/settings.yaml`: collection budgets, request limits, storage paths.
- `config/sources.yaml`: GDELT and RSS sources.
- `config/topics.yaml`: transparent keyword taxonomy.

## Colab

Open `notebooks/phase1_colab.ipynb` in Google Colab to run the same Phase 1 pipeline interactively and download generated outputs. Colab runtimes are ephemeral and not guaranteed schedulers; GitHub Actions handles scheduled collection.

## Automation

`.github/workflows/daily-ingestion.yml` runs every six hours and supports manual dispatch. `.github/workflows/tests.yml` runs tests on pushes and pull requests. The daily workflow commits reports and small processed metadata datasets only. It does not commit the DuckDB working database or raw article bodies. For commits to be pushed using your GitHub identity (rather than the default Actions token), add a repository Actions secret named `GKE_COMMIT_TOKEN` containing a fine-grained token with Contents read/write access. Scheduled ingestion and source-health commits use the GitHub profile identity `Pradnya K` / `68370540+pradnyark@users.noreply.github.com`.

## Dashboard

Run `streamlit run dashboard/app.py`. For a hosted app, deploy `dashboard/app.py` from the `main` branch on [Streamlit Community Cloud](https://share.streamlit.io/). See [the deployment guide](docs/streamlit-deploy.md). The overview reads the committed Parquet archive; the graph and LLM status pages require a successful Phase 2 Colab analysis run. GitHub Actions tests also launch all three dashboard pages using Streamlit's AppTest framework.

## License

This repository retains its existing GNU General Public License v3.0 in `LICENSE`.

## Phase 2 — evidence-grounded intelligence extraction

Phase 2 adds a Colab-run LLM analysis path and a cumulative, provenance-aware knowledge graph.

- Model: Qwen3-1.7B (Apache-2.0 model license; see the model card).
- Runtime: Google Colab + Transformers for manual GPU runs; scheduled runs are supported through an optional dedicated Hugging Face Inference Endpoint.
- Extraction: named entities, reported events, and explicitly stated entity relationships.
- Validation: every accepted entity/event/relationship must carry a verbatim quote from the archived article title or feed snippet. Relationship endpoints must also appear in that quote.
- Resolution: stable entity IDs, conservative alias matching, repeat-event grouping by normalized title/date, and evidence aggregation across sources.
- Graph: nodes, edges, connected components, degree, density, isolated nodes, entity types, and relationship types.
- Outputs: per-article JSON, aggregate JSONL files, graph JSON, and daily Markdown/JSON analysis reports.
- Dashboard: Knowledge Graph Explorer, LLM Analysis Status, and Event Timeline pages with publisher-level evidence coverage.

### Run Phase 2 in Colab

Open [Phase 2 Colab notebook](https://colab.research.google.com/github/pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb).

1. Select a GPU runtime if Colab offers one.
2. Add a Colab secret named `GITHUB_TOKEN` with a fine-grained token restricted to this repository and the **Contents: Read and write** permission. To publish scheduled commits from GitHub Actions under your GitHub profile too, add the same token as a repository Actions secret named `GKE_COMMIT_TOKEN` (Settings → Secrets and variables → Actions).
3. Run all notebook cells. It loads the Parquet archive, analyzes up to 25 unprocessed articles when a GPU is present (3 on CPU), rebuilds the cumulative graph, and commits only analysis outputs and reports to `main`.
4. A push of analysis artifacts triggers `.github/workflows/validate-intelligence.yml`, which runs tests and checks evidence/graph integrity. For unattended extraction, configure the endpoint secrets in [docs/scheduled-inference.md](docs/scheduled-inference.md). For unattended scheduled extraction, configure the endpoint secrets described in [docs/scheduled-inference.md](docs/scheduled-inference.md).

The notebook does not commit model weights, the DuckDB working database, or full article text. A Colab token is read from Colab Secrets at runtime and is not written into notebook source or Git configuration.

### Important automation limitation

The daily article collection remains unattended through GitHub Actions. **Free Colab is an interactive, temporary runtime—not a guaranteed daily scheduler or always-on inference server.** The Colab notebook automatically publishes after you run it, but a person must start the free Colab run. Google documents variable GPU availability, temporary VMs and free-runtime limits. Fully unattended daily LLM inference requires a separately scheduled compute service (for example, Colab Enterprise or a persistent runner); that is not included because it is not a reliably free service.

### Phase 2 data outputs

- `data/intelligence/articles/<article_id>.json`: normalized extraction and source provenance.
- `data/intelligence/entities.jsonl`: entity registry with aliases and source evidence.
- `data/intelligence/events.jsonl`: reported events and evidence links.
- `data/intelligence/relationships.jsonl`: relationship triples and supporting evidence.
- `data/graph/graph.json`: current graph snapshot and health metrics.
- `reports/analysis/YYYY-MM-DD.json|md`: analysis run statistics.

No prediction or causal conclusion is generated in Phase 2. Model-reported confidence is metadata, not calibrated probability. The source quote and source URL remain the basis for reviewing every graph fact.

## Dashboard pages

Run `streamlit run dashboard/app.py`:
- Overview: Phase 1 ingestion metrics and article explorer.
- Knowledge Graph Explorer: filtered graph visualization and node/edge directory.
- LLM Analysis Status: model run coverage and graph composition.
- Event Timeline: reported events, first-reported timestamps, distinct publisher counts and evidence links.

For hosted Streamlit deployments, the dashboard can use published Parquet snapshots and graph JSON. It does not need the local DuckDB working file.

## Development checks

```bash
pytest -q
python scripts/validate_analysis_artifacts.py
```

## Running Phase 2 in Colab

See [the step-by-step Colab/T4 setup guide](docs/colab-setup.md) for GPU selection, GitHub fine-grained token creation, Colab Secrets, execution and troubleshooting.

## Source pool and coverage controls

The RSS pool combines independent international newsrooms, conflict research organizations and primary institutional sources. Current groups include:

- **International reporting:** BBC World, Al Jazeera English, Deutsche Welle, France 24, The Guardian World and The Hindu International.
- **Primary institutions and research:** UN News, UN Geneva, IAEA, World Trade Organization, EU Council/Consilium, NATO, US Department of State, SIPRI and WHO Africa; conflict research includes International Crisis Group.
- **Humanitarian reporting:** ReliefWeb.
- **Discovery:** GDELT DOC API, currently disabled while its endpoint returns repeated HTTP 429 rate-limit responses.

The source list is maintained in `config/sources.yaml`. Each RSS entry records its region and source class for coverage analysis. The collector deduplicates URLs across feeds and distributes the randomized daily article budget round-robin across available source IDs so that high-volume feeds do not consume the whole daily cap.

No publisher is treated as universally neutral or authoritative. Institutional sources are primary for their own statements and actions, not independent arbiters of disputed facts. Reporting from different editorial perspectives should be triangulated before a claim is promoted into the knowledge graph.

### Source health monitoring

A weekly GitHub Actions workflow checks RSS HTTP status, parser status, item count and newest publication timestamp. A feed whose newest item is older than 96 hours is marked degraded even when its URL is reachable; this distinguishes endpoint availability from timely publication. Reports are written to `reports/source-health/`. A source outage is recorded but does not stop collection from the remaining feeds.

Daily archive totals are calculated from unique article IDs across the durable Parquet partitions under `data/processed/`. The DuckDB database is a per-workflow working copy and its row count is reported separately, rather than being presented as the cumulative archive size.

Run locally:

```bash
python scripts/check_source_health.py
```

The health check reads URLs from `config/sources.yaml`; it does not download complete article bodies. Daily ingestion reports also include collected article counts by source, region and source class.


## Phase 3 — faster collection and scheduled intelligence

- News collection runs every six hours through GitHub Actions (four cycles per day). Each cycle targets 60–80 RSS records.
- RSS feed requests execute concurrently with eight workers while the final allocation remains round-robin by source.
- Four sources have been added: International Crisis Group, France 24, NATO and US Department of State. The source-health workflow checks availability and freshness.
- Phase 2 ranks geopolitical topics ahead of incidental general-news stories, writes immutable analysis run history and supports bounded parallel calls to hosted inference.
- The dashboard caches Parquet and graph snapshots for five minutes and adds an Event Timeline page with first-reported time, source coverage counts and evidence links.
- Free Colab remains the manual local-GPU route. Scheduled Qwen analysis requires a dedicated Hugging Face Inference Endpoint; see [the setup guide](docs/scheduled-inference.md). The workflow safely skips LLM inference until its endpoint secrets are configured.
- See [Phase 3 roadmap](docs/phase3-roadmap.md) for the delivered scope and follow-on quality work.
