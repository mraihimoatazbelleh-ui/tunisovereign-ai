
"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
import sys
import streamlit as st

ROOT_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import (APIError,
    get_cooperatives,
    get_telemetry,
    get_anomalies,
    get_zk_receipts,
    is_authenticated,
)

st.set_page_config(
    page_title="TuniSovereign | Overview",
    page_icon="🇹🇳",
    layout="wide",
)

st.title("🇹🇳 TuniSovereign-AI")
st.subheader("Sovereign Command Center")
st.caption("ISG Tunis | DS2 2026–2027")

st.divider()

if not is_authenticated():
    st.warning("Veuillez vous connecter pour accéder aux données.")
    st.info("La page de connexion sera disponible dans le menu du dashboard.")
    st.stop()

try:
    cooperatives = get_cooperatives()
    telemetry = get_telemetry()
    anomalies = get_anomalies()
    receipts = get_zk_receipts()

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Cooperatives",
        cooperatives.get("count", 0),
    )
    col2.metric(
        "Telemetry readings",
        telemetry.get("count", 0),
    )
    col3.metric(
        "Anomalies",
        anomalies.get("count", 0),
    )
    col4.metric(
        "Blockchain receipts",
        receipts.get("count", 0),
    )

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Recent telemetry")
        st.dataframe(
            telemetry.get("results", []),
            use_container_width=True,
        )

    with right:
        st.subheader("Recent anomalies")
        st.dataframe(
            anomalies.get("results", []),
            use_container_width=True,
        )

except APIError as exc:
    st.error(str(exc))

except Exception as exc:
    st.error(f"Dashboard error: {exc}")
