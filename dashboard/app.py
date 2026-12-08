from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import plotly.express as px
import streamlit as st
from gke.storage import query_articles, database_stats

st.set_page_config(page_title="Geopolitical Knowledge Engine", page_icon="🌍", layout="wide")
st.title("🌍 Geopolitical Knowledge Engine")
st.caption("Phase 1 · Evidence-first global news ingestion and research")

database = "data/gke.duckdb"
stats = database_stats(database)
df = query_articles(database, limit=5000)

# On Streamlit Community Cloud, read the compact Parquet snapshots published by CI.
if df.empty:
    parquet_files = sorted(Path("data/processed").glob("**/*.parquet"))
    frames = [pd.read_parquet(path) for path in parquet_files]
    if frames:
        df = pd.concat(frames, ignore_index=True).drop_duplicates("article_id")
        df = df.sort_values("collected_at", ascending=False).head(5000)
        stats = {"articles": len(df), "sources": int(df["source_id"].nunique())}

a, b, c = st.columns(3)
a.metric("Archived articles", f"{stats['articles']:,}")
b.metric("Distinct sources", f"{stats['sources']:,}")
c.metric("Loaded for exploration", f"{len(df):,}")

if df.empty:
    st.info("No data yet. Run python -m gke.cli run locally or trigger the GitHub Actions workflow.")
    st.markdown("### What this dashboard will show")
    st.write("Daily ingestion volume, source coverage, keyword topic coverage and an evidence-linked article explorer.")
    st.stop()

df["collected_at"] = pd.to_datetime(df["collected_at"], utc=True, errors="coerce")
df["day"] = df["collected_at"].dt.date.astype(str)
left, right = st.columns(2)
with left:
    daily = df.groupby("day").size().reset_index(name="articles")
    st.plotly_chart(px.bar(daily, x="day", y="articles", title="Collected articles by day"), use_container_width=True)
with right:
    source_counts = df.groupby("source_name").size().reset_index(name="articles").sort_values("articles", ascending=False)
    st.plotly_chart(px.bar(source_counts, x="source_name", y="articles", title="Source distribution"), use_container_width=True)

topic_rows = []
for _, row in df.iterrows():
    for topic in str(row.get("topics") or "").split(","):
        if topic:
            topic_rows.append({"topic": topic, "article": row["article_id"]})
if topic_rows:
    topic_df = pd.DataFrame(topic_rows).groupby("topic").size().reset_index(name="articles")
    st.plotly_chart(px.bar(topic_df, x="topic", y="articles", title="Keyword topic coverage"), use_container_width=True)

st.subheader("Article explorer")
search = st.text_input("Search titles and summaries")
filtered = df.copy()
if search:
    mask = (
        filtered["title"].fillna("").str.contains(search, case=False, regex=False)
        | filtered["summary"].fillna("").str.contains(search, case=False, regex=False)
    )
    filtered = filtered[mask]
source_options = ["All"] + sorted(filtered["source_name"].dropna().unique().tolist())
source_selected = st.selectbox("Source", source_options)
if source_selected != "All":
    filtered = filtered[filtered["source_name"] == source_selected]
st.dataframe(
    filtered[["published_at", "source_name", "title", "topics", "url"]],
    use_container_width=True, hide_index=True
)
st.caption("Records are source metadata and short snippets. Keyword labels are triage signals, not verified geopolitical conclusions.")
