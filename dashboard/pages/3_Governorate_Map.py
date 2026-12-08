"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import APIError, get_collection

st.set_page_config(
    page_title="Governorate Map | TuniSovereign",
    page_icon="🌍",
    layout="wide",
)

st.title("Governorate Anomaly Map")
st.caption("Geographic distribution of cooperatives and anomalies")

GOVERNORATE_COORDS = {
    "Kasserine": (35.1676, 8.8365),
    "Sidi Bouzid": (35.0382, 9.4849),
    "Gafsa": (34.4250, 8.7842),
}

SEVERITY_COLORS = {
    "NORMAL": "green",
    "LOW": "green",
    "MEDIUM": "orange",
    "CRITICAL": "red",
}

SEVERITY_PRIORITY = {
    "NORMAL": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "CRITICAL": 3,
}


def normalize_collection(data):
    """Convert a DRF paginated response into a list."""
    if isinstance(data, dict):
        return data.get("results", [])
    return data if isinstance(data, list) else []


if not st.session_state.get("access_token"):
    st.warning("Please log in from the Login page.")
    st.stop()

try:
    cooperatives = normalize_collection(
        get_collection("cooperatives", fetch_all=True)
    )
    nodes = normalize_collection(
        get_collection("resource-nodes", fetch_all=True)
    )
    anomalies = normalize_collection(
        get_collection("anomalies", fetch_all=True)
    )

except APIError as exc:
    st.error(str(exc))
    st.stop()

# 1. Determine the maximum severity for each node.
severity_by_node = {}

for anomaly in anomalies:
    node_id = anomaly.get("node")
    severity = str(anomaly.get("severity", "")).upper()

    if node_id is None or severity not in SEVERITY_PRIORITY:
        continue

    current = severity_by_node.get(str(node_id), "NORMAL")

    if SEVERITY_PRIORITY[severity] > SEVERITY_PRIORITY[current]:
        severity_by_node[str(node_id)] = severity

# 2. Connect each node to its cooperative.
nodes_by_coop = {}

for node in nodes:
    coop_id = node.get("coop")
    if coop_id is None:
        continue

    nodes_by_coop.setdefault(str(coop_id), []).append(node)

# 3. Build one map point per cooperative.
map_data = []

for coop in cooperatives:
    governorate = coop.get("governorate")

    if governorate not in GOVERNORATE_COORDS:
        continue

    coop_id = str(coop.get("id"))
    coop_nodes = nodes_by_coop.get(coop_id, [])

    cooperative_severity = "NORMAL"

    for node in coop_nodes:
        node_severity = severity_by_node.get(
            str(node.get("id")), "NORMAL"
        )

        if (
            SEVERITY_PRIORITY[node_severity]
            > SEVERITY_PRIORITY[cooperative_severity]
        ):
            cooperative_severity = node_severity

    latitude, longitude = GOVERNORATE_COORDS[governorate]

    map_data.append({
        "Cooperative": coop.get("name", "Unknown"),
        "Governorate": governorate,
        "Latitude": latitude,
        "Longitude": longitude,
        "Severity": cooperative_severity,
        "Nodes": len(coop_nodes),
    })

if not map_data:
    st.info("No cooperative with available geographic coordinates.")
    st.stop()

df = pd.DataFrame(map_data)

# 4. Dashboard indicators.
col1, col2, col3 = st.columns(3)

col1.metric("Cooperatives", len(df))
col2.metric("Governorates", df["Governorate"].nunique())
col3.metric("Active anomalies", len(anomalies))

st.divider()

# 5. Governorate map.
fig = px.scatter_map(
    df,
    lat="Latitude",
    lon="Longitude",
    color="Severity",
    color_discrete_map=SEVERITY_COLORS,
    hover_name="Cooperative",
    hover_data={
        "Governorate": True,
        "Severity": True,
        "Nodes": True,
        "Latitude": False,
        "Longitude": False,
    },
    zoom=5,
    center={"lat": 34.8, "lon": 9.2},
    map_style="open-street-map",
    size_max=20,
)

fig.update_traces(marker={"size": 18})

fig.update_layout(
    height=600,
    margin={"r": 0, "t": 20, "l": 0, "b": 0},
    legend_title_text="Anomaly severity",
)

st.plotly_chart(fig, use_container_width=True)

st.caption(
    "Positions are approximate geographic reference points "
    "for governorates, not GPS coordinates of sensors."
)

# 6. Cooperative status table.
st.subheader("Cooperative status")

st.dataframe(
    df[["Cooperative", "Governorate", "Nodes", "Severity"]],
    use_container_width=True,
    hide_index=True,
)

