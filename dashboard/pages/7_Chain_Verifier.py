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
import streamlit as st

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import APIError, get_collection

st.set_page_config(
    page_title="On-chain Verifier | TuniSovereign",
    page_icon="⛓️",
    layout="wide",
)

st.title("⛓️ Vérificateur on-chain")
st.caption("Relit chaque règlement dans le contrat TuniSovereignLedger avec Web3.py")

if not st.session_state.get("access_token"):
    st.warning("Connectez-vous depuis la page Login.")
    st.stop()

try:
    with st.spinner("Chargement des reçus..."):
        receipts = get_collection("zk-receipts", fetch_all=True)
except APIError as exc:
    st.error(f"Impossible de charger les reçus : {exc}")
    st.stop()

if isinstance(receipts, dict):
    receipts = receipts.get("results", [])
if not receipts:
    st.info("Aucun reçu enregistré pour le moment. Lancez l'agent depuis l'Agent Console.")
    st.stop()

verifications = st.session_state.setdefault("chain_verifications", {})


def is_simulated(receipt):
    return receipt.get("network_name") == "Offline-Simulated" or (
        not receipt.get("is_verified_on_chain") and not receipt.get("block_number")
    )


def label(receipt):
    result = verifications.get(receipt["id"])
    if result:
        return {"VERIFIED": "Vérifié on-chain", "MISMATCH": "Incohérent"}.get(
            result["status"], "Non vérifiable")
    return "Simulé (hors ligne)" if is_simulated(receipt) else "Ancré (à vérifier)"


rows = [{
    "Reçu": r["id"],
    "Exécution": r.get("agent_execution"),
    "tx_hash": r.get("tx_hash"),
    "Bloc": r.get("block_number"),
    "Réseau": r.get("network_name"),
    "État": label(r),
} for r in receipts]
st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

st.divider()
choice = st.selectbox(
    "Reçu à vérifier",
    receipts,
    format_func=lambda r: f"Reçu #{r['id']} | exécution {r.get('agent_execution')} | {label(r)}",
)

if is_simulated(choice):
    st.info("Ce reçu est **simulé** (blockchain hors ligne au moment du règlement) : "
            "il n'a jamais été envoyé au contrat, il ne sera donc pas retrouvé on-chain.")

if st.button("Vérifier on-chain", type="primary"):
    from contracts.chain_verifier import verify_settlement_on_chain

    public = choice.get("public_inputs_json") or {}
    expected = {
        "governorate": public.get("governorate"),
        "approved_units": public.get("approved_units"),
        "max_quota": public.get("max_quota"),
    }
    with st.spinner("Lecture du contrat..."):
        verifications[choice["id"]] = verify_settlement_on_chain(
            choice["zk_commitment_hash"], tx_hash=choice.get("tx_hash"), expected=expected)
    st.rerun()

result = verifications.get(choice["id"])
if result:
    if result["status"] == "VERIFIED":
        st.success(f"✅ Vérifié on-chain. {result['reason']}")
    elif result["status"] == "MISMATCH":
        st.error(f"❌ {result['reason']}")
    else:
        st.warning(f"⚠️ {result['status']} : {result['reason']}")

    if result.get("on_chain"):
        left, right = st.columns(2)
        with left:
            st.subheader("Valeurs lues dans le contrat")
            st.json({**result["on_chain"], "block_number": result.get("block_number"),
                     "contract_address": result.get("contract_address")})
        with right:
            st.subheader("Vérifications")
            for check in result["checks"]:
                st.write(("✅ " if check["ok"] else "❌ ") + check["name"])
