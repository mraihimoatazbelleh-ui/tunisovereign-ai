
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

from dashboard.api_client import APIError, login, logout, is_authenticated
st.set_page_config(
    page_title="TuniSovereign | Login",
    page_icon="🔐",
    layout="centered",
)

st.title("🔐 Auditor Login")
st.caption("Connexion sécurisée au backend TuniSovereign")

if is_authenticated():
    st.success("Vous êtes connecté.")

    if st.button("Se déconnecter"):
        logout()
        st.rerun()

else:
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Se connecter")

    if submitted:
        if not username or not password:
            st.warning("Veuillez saisir votre identifiant et votre mot de passe.")
        else:
            try:
                login(username, password)
                st.success("Connexion réussie.")
                st.rerun()
            except APIError as exc:
                st.error(str(exc))
