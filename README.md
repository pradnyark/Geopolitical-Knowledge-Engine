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

No API credentials are needed for Phase 1. The default daily budget is randomized between 25 and 60 records. Set a seed with `--seed` for reproducibility.

## Data and source policy

The project stores URLs, publisher/source identifiers, publication dates, collection timestamps, titles, and brief source-provided descriptions where supplied. It does not download or republish full article bodies. Source terms, copyright, attribution, API limits, and takedown requests must be respected. RSS access does not automatically grant permission to republish full text.

GDELT is used as a discovery source, not as a complete or authoritative archive. Feed availability and schemas can change. Review `config/sources.yaml` before enabling feeds.

## Configuration

- `config/settings.yaml`: collection budgets, request limits, storage paths.
- `config/sources.yaml`: GDELT and RSS sources.
- `config/topics.yaml`: transparent keyword taxonomy.

## Colab

Open `notebooks/phase1_colab.ipynb` in Google Colab to run the same Phase 1 pipeline interactively and download generated outputs. Colab runtimes are ephemeral and not guaranteed schedulers; GitHub Actions handles scheduled collection.

## Automation

`.github/workflows/daily-ingestion.yml` runs daily and supports manual dispatch. `.github/workflows/tests.yml` runs tests on pushes and pull requests. The daily workflow commits reports and small processed metadata datasets only. It does not commit the DuckDB working database or raw article bodies.

## Dashboard

Run `streamlit run dashboard/app.py`. Before the first successful ingestion, the dashboard displays an empty-state explanation. After collection, it shows source counts, daily volume, topic coverage and an article explorer.

## License

This repository retains its existing GNU General Public License v3.0 in `LICENSE`.
