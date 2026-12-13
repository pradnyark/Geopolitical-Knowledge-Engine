import json
from pathlib import Path

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
GRAPH_PATH = ROOT / "data/graph/graph.json"

st.title("Knowledge Graph Explorer")
st.caption("Evidence-linked entities, events and relationships extracted from source reporting.")

if not GRAPH_PATH.exists():
    st.warning(
        "Daily news ingestion is working, but the knowledge graph has not been populated. "
        "Run the Phase 2 Colab analysis notebook to extract evidence-linked entities and events."
    )
    st.markdown(
        "[Open the Phase 2 Colab notebook](https://colab.research.google.com/github/"
        "pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb)"
    )
    st.stop()

@st.cache_data(ttl=300)
def load_graph(path, modified_ns, file_size):
    return json.loads(Path(path).read_text(encoding="utf-8"))

graph = load_graph(
    str(GRAPH_PATH), GRAPH_PATH.stat().st_mtime_ns, GRAPH_PATH.stat().st_size
)
nodes = graph.get("nodes", [])
edges = graph.get("edges", [])
metrics = graph.get("metrics", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Nodes", metrics.get("nodes", 0))
c2.metric("Edges", metrics.get("edges", 0))
c3.metric("Components", metrics.get("connected_components", 0))
c4.metric("Isolated nodes", metrics.get("isolated_nodes", 0))

if not nodes:
    st.warning(
        "The current graph snapshot is empty. This is expected until a successful Phase 2 "
        "LLM extraction run is published; daily ingestion alone does not create graph nodes."
    )
    st.markdown(
        "[Run Phase 2 in Google Colab](https://colab.research.google.com/github/"
        "pradnyark/Geopolitical-Knowledge-Engine/blob/main/notebooks/phase2_colab.ipynb)"
    )

types = sorted({n.get("type", "unknown") for n in nodes})
selected_types = st.multiselect("Node types", types, default=types)
filtered_nodes = [n for n in nodes if n.get("type", "unknown") in selected_types]
limit = st.slider("Maximum nodes in visualization", min_value=20, max_value=250, value=100, step=10)
filtered_nodes = filtered_nodes[:limit]
visible_ids = {n["id"] for n in filtered_nodes}
filtered_edges = [e for e in edges if e.get("source") in visible_ids and e.get("target") in visible_ids]

if filtered_nodes:
    graph_nx = nx.Graph()
    graph_nx.add_nodes_from(visible_ids)
    graph_nx.add_edges_from((e["source"], e["target"]) for e in filtered_edges)
    positions = nx.spring_layout(graph_nx, seed=17, iterations=50)

    edge_x, edge_y = [], []
    for edge in filtered_edges:
        x0, y0 = positions[edge["source"]]
        x1, y1 = positions[edge["target"]]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])
    edge_trace = go.Scatter(x=edge_x, y=edge_y, mode="lines",
                            line={"width": 1}, hoverinfo="none")
    node_x, node_y, labels, hover = [], [], [], []
    for node in filtered_nodes:
        x, y = positions[node["id"]]
        node_x.append(x)
        node_y.append(y)
        labels.append(node.get("label", node["id"]))
        hover.append(
            f"{node.get('type')} · {node.get('label')}<br>"
            f"Evidence records: {node.get('evidence_count', 0)}"
        )
    node_trace = go.Scatter(
        x=node_x, y=node_y, mode="markers+text",
        text=labels, textposition="top center", hovertext=hover, hoverinfo="text",
        marker={"size": 12, "line": {"width": 1}}
    )
    fig = go.Figure(data=[edge_trace, node_trace])
    fig.update_layout(title="Knowledge graph (filtered view)", showlegend=False,
                      margin={"l": 10, "r": 10, "t": 45, "b": 10},
                      xaxis={"visible": False}, yaxis={"visible": False})
    st.plotly_chart(fig, use_container_width=True)

st.subheader("Relationship records")
if filtered_edges:
    st.dataframe(filtered_edges, use_container_width=True, hide_index=True)
else:
    st.caption("No edges match the selected node types and visualization limit.")

st.subheader("Node directory")
st.dataframe(
    [{"id": n["id"], "label": n.get("label"), "type": n.get("type"),
      "evidence_count": n.get("evidence_count", 0)} for n in filtered_nodes],
    use_container_width=True, hide_index=True
)
st.caption("The layout is a visualization, not a geographic map. Every node and edge should be read with its underlying evidence.")
