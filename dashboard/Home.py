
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

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dashboard.api_client import is_authenticated

st.set_page_config(
    page_title="TuniSovereign | Home",
    page_icon="🇹🇳",
    layout="wide",
)

st.title("🇹🇳 TuniSovereign-AI")
st.subheader("Sovereign Command Center")
st.caption("ISG Tunis | DS2 2026–2027")

st.divider()

if is_authenticated():
    st.success("Vous êtes connecté.")
else:
    st.warning("Veuillez vous connecter pour accéder aux données.")
    st.info("Ouvrez la page Login depuis le menu latéral.")
