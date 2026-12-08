"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import refresh_access_token
from dashboard.live_client import LiveAuthError, LiveError, fetch_events, new_state

st.set_page_config(page_title="Live Events | TuniSovereign", page_icon="📡", layout="wide")

st.title("📡 Flux temps réel")
st.caption("Nouvelles anomalies et exécutions de l'agent, sans recharger la page "
           "(Server-Sent Events, mise à jour toutes les 2 secondes)")

if not st.session_state.get("access_token"):
    st.warning("Connectez-vous depuis la page Login.")
    st.stop()

live = st.session_state.setdefault("live_feed", {"state": new_state(), "rows": [], "error": None})
st.toggle("Pause", key="live_paused")


def describe(name, data):
    if name == "anomaly":
        return {"Type": "Anomalie", "Nœud": data["node_code"], "Gouvernorat": data["governorate"],
                "Gravité / statut": data["severity"],
                "Détail": f"{data['anomaly_type']} (score {data['isolation_forest_score']:.2f})"}
    return {"Type": "Exécution agent", "Nœud": data.get("node_code"), "Gouvernorat": "",
            "Gravité / statut": data.get("agent_status"),
            "Détail": (data.get("final_explanation") or "en cours...")[:110]}


def poll():
    token = st.session_state["access_token"]
    for attempt in range(2):
        try:
            return fetch_events(token, live["state"])
        except LiveAuthError:
            if attempt == 1 or not refresh_access_token():
                raise
            token = st.session_state["access_token"]


@st.fragment(run_every=2)
def live_feed():
    if not st.session_state.get("live_paused"):
        try:
            events = poll()
            live["error"] = None
        except (LiveAuthError, LiveError) as exc:
            events, live["error"] = [], str(exc)
        for name, data in events:
            if name == "hello":
                continue
            row = describe(name, data)
            row["Heure"] = datetime.now().strftime("%H:%M:%S")
            row["_key"] = f"{name}-{data['id']}"
            live["rows"] = [r for r in live["rows"] if r["_key"] != row["_key"]]
            live["rows"].insert(0, row)
        live["rows"] = live["rows"][:100]

    if live["error"]:
        st.error(live["error"])
    rows = live["rows"]
    left, middle, right = st.columns(3)
    left.metric("Événements reçus", len(rows))
    middle.metric("Anomalies CRITICAL", sum(1 for r in rows if r["Type"] == "Anomalie"
                                            and r["Gravité / statut"] == "CRITICAL"))
    right.metric("Exécutions agent", sum(1 for r in rows if r["Type"] == "Exécution agent"))
    if rows:
        st.dataframe(pd.DataFrame(rows)[["Heure", "Type", "Nœud", "Gouvernorat", "Gravité / statut", "Détail"]],
                     width="stretch", hide_index=True)
    else:
        st.info("En attente de nouveaux événements... Injectez une anomalie ou lancez l'agent.")


live_feed()
