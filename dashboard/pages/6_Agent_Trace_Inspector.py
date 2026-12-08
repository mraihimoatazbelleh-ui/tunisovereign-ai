
"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
import sys
import json

import streamlit as st
import pandas as pd

ROOT_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import APIError, get_agent_runs

st.set_page_config(
    page_title="Agent Trace Inspector | TuniSovereign",
    page_icon="🔍",
    layout="wide",
)

st.title("🔍 Agent Trace Inspector")
st.caption("Historique et inspection du Sovereign Agent Loop")

if not st.session_state.get("access_token"):
    st.warning("Connectez-vous depuis la page Login.")
    st.stop()


def display_json(value):
    st.json(value if value is not None else {})


def normalize_list(value):
    if isinstance(value, list):
        return value
    return []


try:
    with st.spinner("Chargement de l'historique..."):
        executions = get_agent_runs()
except APIError as exc:
    st.error(f"Impossible de charger l'historique : {exc}")
    st.stop()

if isinstance(executions, dict):
    executions = executions.get("results", [])

if not executions:
    st.info("Aucune exécution enregistrée pour le moment.")
    st.stop()

executions = sorted(
    executions,
    key=lambda item: item.get("created_at", ""),
    reverse=True,
)

st.subheader("Historique des exécutions")

history_rows = []

for execution in executions:
    history_rows.append({
        "ID": execution.get("id"),
        "NÅ“ud": (
            execution.get("node_code")
            or execution.get("node")
            or "N/A"
        ),
        "Statut": execution.get("agent_status", "UNKNOWN"),
        "Déclencheur": execution.get("trigger_source", "N/A"),
        "Date": execution.get("created_at", "N/A"),
        "Corrections": execution.get("correction_iterations", 0),
    })

st.dataframe(
    pd.DataFrame(history_rows),
    use_container_width=True,
    hide_index=True,
)

options = {}

for execution in executions:
    label = (
        f"#{execution.get('id')} | "
        f"{execution.get('agent_status', 'UNKNOWN')} | "
        f"{execution.get('created_at', 'Date inconnue')}"
    )
    options[label] = execution

selected_label = st.selectbox(
    "Sélectionner une exécution",
    options=list(options.keys()),
)

execution = options[selected_label]

st.divider()
st.subheader("Détails de l'exécution")

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        "Statut",
        execution.get("agent_status", "UNKNOWN"),
    )

with col2:
    st.metric(
        "Corrections",
        execution.get("correction_iterations", 0),
    )

with col3:
    st.metric(
        "Confiance anomalie",
        f"{execution.get('confidence_score', 0):.2%}",
    )

st.markdown("### Message utilisateur")
st.write(execution.get("darja_transcript") or "Aucun message enregistré.")

st.markdown("### Intention interprétée")
display_json(execution.get("parsed_intent_json"))

st.markdown("### Skills et trace LangGraph")

trace = normalize_list(execution.get("skills_executed"))

if trace:
    for index, step in enumerate(trace, start=1):
        st.write(f"**{index}.** {step}")
else:
    st.info("Aucune trace enregistrée.")

st.markdown("### Appels MCP")
mcp_calls = normalize_list(execution.get("mcp_tools_invoked"))

if not mcp_calls:
    mcp_calls = [
        str(step).split("::", 1)[1]
        for step in trace
        if str(step).startswith("FastMCP::")
    ]

if mcp_calls:
    st.dataframe(
        pd.DataFrame({"Outil MCP": mcp_calls}),
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("Aucun appel MCP enregistré.")

st.markdown("### Explication finale")
st.write(
    execution.get("final_explanation")
    or execution.get("final_recommendation")
    or "Aucune explication enregistrée."
)

st.markdown("### Reçu Zero-Knowledge")

receipt = execution.get("zk_receipt")

if receipt:
    st.success("Un reçu ZK est associé à cette exécution.")
    st.json(receipt)
else:
    if execution.get("agent_status") == "NO_POLICY":
        st.warning("NO_POLICY : aucun reçu ZK attendu, aucune allocation effectuée.")
    else:
        st.info("Aucun reçu ZK disponible pour cette exécution.")

with st.expander("Données REST brutes"):
    st.json(execution)
