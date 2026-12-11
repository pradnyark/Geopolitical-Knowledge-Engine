# Deploy the Geopolitical Knowledge Engine dashboard

## Current deployment state

The repository contains a Streamlit application and two multipage views. GitHub Actions collects news and commits Parquet snapshots, but it does not host a Streamlit server. A public Streamlit Community Cloud deployment must be created separately; the repository does not contain a configured public app URL.

## Deploy on Streamlit Community Cloud

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and sign in with the GitHub account that owns this repository.
2. Choose **Create app** and select repository `pradnyark/Geopolitical-Knowledge-Engine`.
3. Select branch `main`.
4. Set **Main file path** to `dashboard/app.py`.
5. Leave the app root at the repository root, then deploy.
6. When the deployment finishes, open the app URL shown by Community Cloud.

The required runtime packages are already listed in `requirements.txt`. The app reads the versioned Parquet files under `data/processed/`, so it does not depend on the ephemeral DuckDB database created by a GitHub Actions runner. The Parquet archive currently contains 143 unique article records across 13 sources, based on the December 11, 2026 ingestion report.

## What should appear

- **Overview:** archived article count, number of sources, daily volume, source distribution, topic triage and searchable article titles/URLs.
- **Knowledge Graph Explorer:** entities, events and relationships after a successful Phase 2 analysis run is published.
- **LLM Analysis Status:** latest Phase 2 run report, number processed/failed, pending articles and graph metrics.

Daily ingestion and Phase 2 analysis are separate. The overview can show collected articles while the graph remains empty until the Colab notebook has successfully analyzed articles and published the graph files.

## Updating the hosted app

The Community Cloud app tracks the selected GitHub branch. New commits to `main` are picked up by the deployment. After a daily ingestion commit, refresh the app or use its app menu to restart it if the data snapshot has not refreshed.

## Troubleshooting

- **The whole app is blank or fails to start:** open the app menu and check **Manage app → Logs**. Confirm the main file path is exactly `dashboard/app.py` and the branch is `main`.
- **The Overview shows zero articles:** confirm the latest `data/processed/YYYY/MM/DD/articles.parquet` files are committed to `main`; then check the Daily ingestion workflow and restart the app.
- **The graph shows zero nodes:** this is not a Phase 1 ingestion failure. Run the Phase 2 Colab notebook and check `reports/analysis/` and `data/graph/graph.json`.
- **A local test shows no data:** run the app from the repository root with `streamlit run dashboard/app.py`.

The Streamlit smoke tests run in GitHub Actions on every push and pull request. They check that the overview and both pages execute without Streamlit exceptions; they do not replace a live Community Cloud deployment check.
