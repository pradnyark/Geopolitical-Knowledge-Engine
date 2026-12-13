import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
EVENTS_PATH = ROOT / "data/intelligence/events.jsonl"

st.title("Event Timeline")
st.caption(
    "Evidence-backed reported events with first-publication timing, publisher coverage "
    "and source links. Publisher count is a coverage indicator, not a truth score."
)

if not EVENTS_PATH.exists():
    st.info("No event records have been published yet. Run Phase 2 to extract reported events.")
    st.stop()


@st.cache_data(ttl=300)
def load_event_records(path, modified_ns, file_size):
    records = []
    with Path(path).open("r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


events = load_event_records(
    str(EVENTS_PATH), EVENTS_PATH.stat().st_mtime_ns, EVENTS_PATH.stat().st_size
)
if not events:
    st.info("The event registry is empty.")
    st.stop()

rows = []
for event in events:
    evidence = event.get("evidence", [])
    source_names = event.get("source_names") or sorted({
        item.get("source_name", "Unknown source") for item in evidence
    })
    source_count = event.get("source_count") or len({
        item.get("source_id") or item.get("source_name") for item in evidence
    })
    first_reported = event.get("first_reported_at") or next(
        (item.get("published_at") for item in evidence if item.get("published_at")), None
    )
    rows.append({
        "event": event.get("label") or event.get("title") or "Untitled event",
        "event_type": event.get("event_type", "other"),
        "event_date": event.get("event_date"),
        "first_reported_at": first_reported,
        "location": event.get("location") or "Not stated",
        "source_count": int(source_count),
        "sources": ", ".join(source_names),
        "evidence_count": int(event.get("evidence_count", len(evidence))),
        "evidence": evidence,
    })

frame = pd.DataFrame(rows)
frame["timeline_date"] = pd.to_datetime(
    frame["event_date"].fillna(frame["first_reported_at"]), utc=True, errors="coerce"
)

left, right = st.columns(2)
with left:
    type_options = ["All"] + sorted(frame["event_type"].dropna().unique().tolist())
    selected_type = st.selectbox("Event type", type_options)
with right:
    max_sources = max(1, int(frame["source_count"].max()))
    if max_sources > 1:
        min_sources = st.slider(
            "Minimum distinct publishers", min_value=1,
            max_value=max_sources, value=1
        )
    else:
        min_sources = 1
        st.caption("All currently indexed events have one publisher.")

filtered = frame.copy()
if selected_type != "All":
    filtered = filtered[filtered["event_type"] == selected_type]
filtered = filtered[filtered["source_count"] >= min_sources]

a, b, c = st.columns(3)
a.metric("Reported events", len(filtered))
b.metric("Distinct publishers represented", len({
    source.strip()
    for names in filtered["sources"].tolist()
    for source in names.split(",") if source.strip()
}))
c.metric("Multi-source events", int((filtered["source_count"] > 1).sum()))

dated = filtered.dropna(subset=["timeline_date"])
if not dated.empty:
    fig = px.scatter(
        dated, x="timeline_date", y="event_type", color="event_type",
        hover_name="event", hover_data=["location", "source_count", "sources"],
        title="Reported event timeline"
    )
    fig.update_layout(showlegend=False, xaxis_title="Event date or first reported time",
                      yaxis_title="Event category")
    st.plotly_chart(fig, use_container_width=True)
else:
    st.caption("No explicit event dates or source publication timestamps are available yet.")

st.subheader("Event records and evidence")
for _, row in filtered.sort_values("timeline_date", ascending=False, na_position="last").iterrows():
    label = f"{row['event']} · {row['source_count']} publisher(s)"
    with st.expander(label):
        st.write(f"**Event type:** {row['event_type']}")
        st.write(f"**Event date:** {row['event_date'] or 'Not stated'}")
        st.write(f"**First reported:** {row['first_reported_at'] or 'Not available'}")
        st.write(f"**Location:** {row['location']}")
        st.write(f"**Publishers:** {row['sources']}")
        st.write(f"**Evidence records:** {row['evidence_count']}")
        for evidence in row["evidence"]:
            st.markdown(
                f"- [{evidence.get('source_name') or 'Source'}]({evidence.get('url')}) "
                f"— “{evidence.get('quote') or ''}”"
            )
