from pathlib import Path
import sys
import json

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gke.storage import query_articles, database_stats

DATA_DIR = ROOT / "data"
PARQUET_DIR = DATA_DIR / "processed"
DAILY_REPORT_DIR = ROOT / "reports" / "daily"
DATABASE = DATA_DIR / "gke.duckdb"

st.set_page_config(page_title="Geopolitical Knowledge Engine", page_icon="🌍", layout="wide")
st.title("🌍 Geopolitical Knowledge Engine")
st.caption("Global news archive · Multi-source coverage · Evidence-first geopolitical research")

# Parquet snapshots are the durable, versioned archive used by hosted deployments.
# DuckDB is a per-run working database and can contain only the current runner's batch.
parquet_files = sorted(PARQUET_DIR.glob("**/*.parquet"))
file_manifest = tuple(
    (str(path), path.stat().st_size, path.stat().st_mtime_ns)
    for path in parquet_files
)

@st.cache_data(ttl=300, show_spinner="Loading article archive…")
def load_archive_snapshot(manifest, database_path):
    if not manifest:
        return query_articles(database_path, limit=5000)
    frames = [pd.read_parquet(path) for path, _size, _mtime in manifest]
    return pd.concat(frames, ignore_index=True).drop_duplicates("article_id")

df = load_archive_snapshot(file_manifest, str(DATABASE))
parquet_available = bool(file_manifest)

# Capture full archive metrics before limiting the interactive table.
if parquet_available:
    archive_articles = int(df["article_id"].nunique()) if "article_id" in df else len(df)
    archive_sources = int(df["source_id"].nunique()) if "source_id" in df else 0
else:
    archive = database_stats(str(DATABASE))
    archive_articles = int(archive.get("articles", 0))
    archive_sources = int(archive.get("sources", 0))

if not df.empty:
    for column in ("published_at", "collected_at"):
        if column not in df:
            df[column] = pd.NaT
        df[column] = pd.to_datetime(df[column], utc=True, errors="coerce")
    df["_sort_time"] = df["published_at"].fillna(df["collected_at"])
    df = df.sort_values("_sort_time", ascending=False).drop(columns=["_sort_time"])
    df = df.head(5000)

latest_daily = None
daily_reports = sorted(DAILY_REPORT_DIR.glob("*.json")) if DAILY_REPORT_DIR.exists() else []
if daily_reports:
    try:
        latest_daily = json.loads(daily_reports[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        latest_daily = None

a, b, c, d = st.columns(4)
a.metric("Archived articles", f"{archive_articles:,}")
b.metric("Distinct sources", f"{archive_sources:,}")
c.metric("Loaded for exploration", f"{len(df):,}")
d.metric("Latest ingestion date (UTC)", str((latest_daily or {}).get("date_utc", "—")))

if latest_daily:
    st.subheader("Latest ingestion")
    run_a, run_b, run_c = st.columns(3)
    run_a.metric("Collected in latest run", f"{latest_daily.get('collected', 0):,}")
    run_b.metric("New records inserted", f"{latest_daily.get('inserted', 0):,}")
    run_c.metric("Source errors", f"{len(latest_daily.get('errors', [])):,}")
    if latest_daily.get("errors"):
        st.warning("One or more sources reported errors. See the daily report for details.")
    st.caption(
        "Topic labels below are keyword-based triage signals. They are not model-verified "
        "events or geopolitical conclusions."
    )

if df.empty:
    st.warning(
        "No article snapshot is available in this deployment. Confirm that the app is "
        "deployed from the main branch with repository root as the app root, then check "
        "the Daily ingestion workflow."
    )
    st.stop()

df["day"] = df["collected_at"].dt.date.astype("string").fillna("unknown")
left, right = st.columns(2)
with left:
    daily = df.groupby("day").size().reset_index(name="articles")
    st.plotly_chart(
        px.bar(daily, x="day", y="articles", title="Collected articles by day"),
        use_container_width=True
    )
with right:
    source_counts = (
        df.groupby("source_name").size().reset_index(name="articles")
        .sort_values("articles", ascending=False)
    )
    st.plotly_chart(
        px.bar(source_counts, x="source_name", y="articles", title="Source distribution"),
        use_container_width=True
    )

topic_rows = []
for _, row in df.iterrows():
    for topic in str(row.get("topics") or "").split(","):
        if topic:
            topic_rows.append({"topic": topic, "article": row["article_id"]})
if topic_rows:
    topic_df = pd.DataFrame(topic_rows).groupby("topic").size().reset_index(name="articles")
    st.plotly_chart(
        px.bar(topic_df, x="topic", y="articles", title="Keyword topic coverage"),
        use_container_width=True
    )

st.subheader("Article explorer")
search = st.text_input("Search titles and summaries")
filtered = df.copy()
if search:
    mask = (
        filtered["title"].fillna("").astype(str).str.contains(search, case=False, regex=False)
        | filtered["summary"].fillna("").astype(str).str.contains(search, case=False, regex=False)
    )
    filtered = filtered[mask]
source_options = ["All"] + sorted(filtered["source_name"].dropna().astype(str).unique().tolist())
source_selected = st.selectbox("Source", source_options)
if source_selected != "All":
    filtered = filtered[filtered["source_name"] == source_selected]

visible_columns = [
    column for column in ("published_at", "source_name", "title", "topics", "url")
    if column in filtered.columns
]
st.dataframe(filtered[visible_columns], use_container_width=True, hide_index=True)
st.caption(
    "The archive contains article metadata and short publisher-provided snippets, not full article text. "
    "Use the source URL to review the original reporting."
)
