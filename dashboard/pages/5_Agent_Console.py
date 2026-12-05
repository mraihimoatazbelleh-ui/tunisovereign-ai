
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

from dashboard.api_client import (
    APIError,
    create_agent_run,
    get_collection,
)

st.set_page_config(
    page_title="Darja Agent Console | TuniSovereign",
    page_icon="🤖",
    layout="wide",
)

st.title("🤖 Darja Agent Console")
st.caption("Lancer le Sovereign Agent Loop en Darja ou en français")

if not st.session_state.get("access_token"):
    st.warning("Connectez-vous depuis la page Login.")
    st.stop()


def normalize_collection(data):
    if isinstance(data, dict):
        return data.get("results", [])
    return data if isinstance(data, list) else []


try:
    nodes = normalize_collection(
        get_collection("resource-nodes", fetch_all=True)
    )
except APIError as exc:
    st.error(f"Impossible de charger les nœuds : {exc}")
    st.stop()

if not nodes:
    st.warning("Aucun nœud disponible.")
    st.stop()

nodes = sorted(nodes, key=lambda node: node.get("node_code", ""))

node_options = {
    f"{node.get('node_code', 'N/A')} — "
    f"{node.get('governorate', 'Région inconnue')}": node
    for node in nodes
}

with st.form("agent_console_form"):
    st.subheader("1. Sélection du nœud")

    selected_label = st.selectbox(
        "Nœud de ressource",
        options=list(node_options.keys()),
    )
    selected_node = node_options[selected_label]

    st.subheader("2. Message de l'utilisateur")

    darja_input = st.text_area(
        "Message en Darja ou en français",
        placeholder=(
            "Exemple : الماء ناقص في الحقل، "
            "يلزمنا نوزعوا الماء..."
        ),
        height=130,
    )

    st.subheader("3. Mesures de télémétrie")

    col1, col2, col3 = st.columns(3)

    with col1:
        moisture_pct = st.number_input(
            "Humidité (%)",
            min_value=0.0,
            max_value=100.0,
            value=28.4,
            step=0.5,
        )

    with col2:
        temp_c = st.number_input(
            "Température (°C)",
            value=37.2,
            step=0.5,
        )

    with col3:
        flow_l_min = st.number_input(
            "Débit (L/min)",
            min_value=0.0,
            value=182.0,
            step=1.0,
        )

    submitted = st.form_submit_button(
        "🚀 Lancer l'agent",
        type="primary",
        use_container_width=True,
    )

if submitted:
    if not darja_input.strip():
        st.error("Veuillez saisir un message.")
        st.stop()

    payload = {
        "node_code": selected_node["node_code"],
        "darja_input": darja_input.strip(),
        "moisture_pct": moisture_pct,
        "temp_c": temp_c,
        "flow_l_min": flow_l_min,
    }

    with st.spinner("Exécution du Sovereign Agent Loop..."):
        try:
            result = create_agent_run(payload)
            st.session_state["last_agent_run"] = result

            st.success("Exécution terminée.")

            status_value = result.get("agent_status", "UNKNOWN")
            st.metric("Statut de l'agent", status_value)

            explanation = result.get("final_explanation", "")
            if explanation:
                st.subheader("Explication finale")
                st.write(explanation)

            if result.get("tx_hash"):
                st.subheader("Preuve ZK")
                st.code(result["tx_hash"])

            st.info(
                "Consultez la page Agent Trace Inspector "
                "pour examiner les détails de cette exécution."
            )

        except APIError as exc:
            st.error(f"Erreur API : {exc}")
