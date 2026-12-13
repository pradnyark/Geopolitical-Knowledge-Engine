import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = ROOT / "reports/analysis"
GRAPH_PATH = ROOT / "data/graph/graph.json"

st.title("LLM Analysis Status")
st.caption("Phase 2 article extraction, model coverage and evidence validation status.")

reports = sorted(REPORT_DIR.glob("*.json")) if REPORT_DIR.exists() else []
if not reports:
    st.warning(
        "No LLM analysis has been published. Daily ingestion is a separate process; "
        "it stores news metadata but does not run the Qwen model or create graph records."
    )
    st.markdown(
        "[Open the Phase 2 Colab notebook](https://colab.research.google.com/github/"
        "pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb)"
    )
    st.stop()

latest = json.loads(reports[-1].read_text(encoding="utf-8"))
graph = json.loads(GRAPH_PATH.read_text(encoding="utf-8")) if GRAPH_PATH.exists() else {}
metrics = graph.get("metrics", latest.get("graph_metrics", {}))

a, b, c, d = st.columns(4)
a.metric("Articles analyzed", latest.get("articles_analyzed_total", 0))
b.metric("New this run", latest.get("articles_processed_this_run", 0))
c.metric("Graph nodes", metrics.get("nodes", 0))
d.metric("Graph edges", metrics.get("edges", 0))

run_status = latest.get("run_status", "legacy report")
st.write(f"**Latest analysis date (UTC):** {latest.get('date_utc', 'unknown')}")
if latest.get("run_at_utc"):
    st.write(f"**Latest run timestamp (UTC):** {latest['run_at_utc']}")
st.write(f"**Run status:** {run_status}")
st.write(f"**Model:** {latest.get('model_id', 'unknown')}")
st.write(f"**Pending in loaded archive:** {latest.get('pending_articles', 'unknown')}")
st.write(f"**Failures in latest run:** {latest.get('articles_failed_this_run', 0)}")
run_metrics = latest.get("run_metrics", {})
if run_metrics:
    st.write(
        "**Extracted this run —** "
        f"Entities: {run_metrics.get('entities', 0)} · "
        f"Events: {run_metrics.get('events', 0)} · "
        f"Relationships: {run_metrics.get('relationships', 0)}"
    )

if metrics.get("nodes", 0) == 0 and latest.get("articles_analyzed_total", 0) == 0:
    st.error(
        "No articles have been successfully analyzed yet. The latest committed report is "
        "a legacy failed run; rerun the updated Colab notebook to retry the queued articles."
    )
    st.markdown(
        "[Run Phase 2 in Google Colab](https://colab.research.google.com/github/"
        "pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb)"
    )

if latest.get("failures"):
    st.subheader("Failed article analyses")
    st.dataframe(pd.DataFrame(latest["failures"]), use_container_width=True, hide_index=True)

st.subheader("Graph composition")
nodes_by_type = metrics.get("nodes_by_type", {})
edges_by_predicate = metrics.get("edges_by_predicate", {})
left, right = st.columns(2)
with left:
    st.write("Nodes by type")
    if nodes_by_type:
        st.bar_chart(pd.Series(nodes_by_type, name="nodes"))
    else:
        st.caption("No extracted entity or event nodes yet.")
with right:
    st.write("Edges by relationship")
    if edges_by_predicate:
        st.bar_chart(pd.Series(edges_by_predicate, name="edges"))
    else:
        st.caption("No evidence-supported relationships yet.")

st.caption("LLM confidence values are model-reported metadata, not calibrated probabilities. Verbatim evidence validation is applied before records enter the graph.")
