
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
import plotly.graph_objects as go
import streamlit as st

ROOT_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from dashboard.api_client import APIError, get_collection
from tunisovereign_core.ml.constants import MOISTURE_THRESHOLD_PCT

st.set_page_config(
    page_title="Humidity Telemetry | TuniSovereign",
    page_icon="ðŸ’§",
    layout="wide",
)

st.title("Soil Humidity Telemetry")
st.caption("Surveillance de l'humiditÃ© du sol et dÃ©tection des mesures critiques")

if not st.session_state.get("access_token"):
    st.warning("Veuillez vous connecter depuis la page Login.")
    st.stop()


@st.fragment(run_every="30s")
def humidity_dashboard():
    st.caption("Actualisation automatique toutes les 30 secondes")

    try:
        readings = get_collection(
            "telemetry",
            params={"metric_type": "MOISTURE"},
            fetch_all=True,
        )

        if isinstance(readings, dict):
            readings = readings.get("results", [])

    except APIError as exc:
        st.error(f"Erreur API : {exc}")
        return

    if not readings:
        st.info("Aucune mesure d'humiditÃ© disponible.")
        return

    df = pd.DataFrame(readings)

    required_columns = {"timestamp", "value", "node"}
    if not required_columns.issubset(df.columns):
        st.error("Le format des donnÃ©es retournÃ©es par l'API est incomplet.")
        return

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["timestamp", "value"])
    df = df.sort_values("timestamp")

    if df.empty:
        st.info("Aucune mesure exploitable.")
        return

    df["status"] = df["value"].apply(
        lambda value: (
            "CRITICAL"
            if value < MOISTURE_THRESHOLD_PCT
            else "NORMAL"
        )
    )

    critical_count = int((df["status"] == "CRITICAL").sum())
    latest_value = float(df.iloc[-1]["value"])
    average_value = float(df["value"].mean())

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Measurements", len(df))
    col2.metric("Latest humidity", f"{latest_value:.2f}%")
    col3.metric("Average humidity", f"{average_value:.2f}%")
    col4.metric("Critical measurements", critical_count)

    st.divider()

    node_options = ["All nodes"] + sorted(
        df["node"].dropna().astype(str).unique().tolist()
    )
    selected_node = st.selectbox("Select resource node", node_options)

    if selected_node != "All nodes":
        df = df[df["node"].astype(str) == selected_node]

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=df["timestamp"],
            y=df["value"],
            mode="lines+markers",
            name="Soil humidity",
            line=dict(width=2),
            marker=dict(size=6),
        )
    )

    fig.add_hline(
        y=MOISTURE_THRESHOLD_PCT,
        line_dash="dash",
        line_color="red",
        annotation_text=f"Critical threshold: {MOISTURE_THRESHOLD_PCT}%",
    )

    critical_df = df[df["value"] < MOISTURE_THRESHOLD_PCT]

    fig.add_trace(
        go.Scatter(
            x=critical_df["timestamp"],
            y=critical_df["value"],
            mode="markers",
            name="Critical readings",
            marker=dict(color="red", size=11, symbol="x"),
        )
    )

    fig.update_layout(
        title="Soil humidity over time",
        xaxis_title="Timestamp",
        yaxis_title="Humidity (%)",
        height=500,
        hovermode="x unified",
        legend_title="Measurements",
    )

    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        f"Source: TuniSovereign REST API | "
        f"Threshold: {MOISTURE_THRESHOLD_PCT}%"
    )

    st.subheader("Critical humidity readings")

    if critical_df.empty:
        st.success("Aucune mesure sous le seuil critique.")
    else:
        st.dataframe(
            critical_df[["timestamp", "node", "value", "status"]],
            use_container_width=True,
            hide_index=True,
        )

    st.caption(f"Last data timestamp: {df['timestamp'].max()}")


humidity_dashboard()

