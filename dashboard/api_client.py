
"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
from urllib.parse import urljoin

import requests
import streamlit as st


# URL du backend Django, surchargeable avec une variable d'environnement.
API_BASE_URL = os.getenv(
    "TUNISOVEREIGN_API_URL",
    "http://127.0.0.1:8000",
).rstrip("/") + "/"


class APIError(Exception):
    """Erreur retournée par l'API TuniSovereign."""


def _url(path):
    """Construit une URL à partir du chemin API."""
    return urljoin(API_BASE_URL, path.lstrip("/"))


def login(username, password):
    """Authentifie l'utilisateur et conserve les tokens JWT."""
    try:
        response = requests.post(
            _url("api/auth/login/"),
            json={"username": username, "password": password},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

        st.session_state["access_token"] = data["access"]
        st.session_state["refresh_token"] = data["refresh"]

        return data

    except requests.RequestException as exc:
        raise APIError(f"Échec de connexion : {exc}") from exc
    except (KeyError, ValueError) as exc:
        raise APIError("Réponse JWT invalide.") from exc


def logout():
    """Supprime les tokens de la session Streamlit."""
    st.session_state.pop("access_token", None)
    st.session_state.pop("refresh_token", None)


def is_authenticated():
    """Indique si un token d'accès est présent."""
    return bool(st.session_state.get("access_token"))


def refresh_access_token():
    """Renouvelle le token d'accès à l'aide du refresh token."""
    refresh = st.session_state.get("refresh_token")

    if not refresh:
        logout()
        return False

    try:
        response = requests.post(
            _url("api/auth/refresh/"),
            json={"refresh": refresh},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

        st.session_state["access_token"] = data["access"]
        return True

    except (requests.RequestException, KeyError, ValueError):
        logout()
        return False


def api_request(method, path, **kwargs):
    """Effectue une requête JWT et renouvelle le token après un 401."""
    token = st.session_state.get("access_token")

    if not token:
        raise APIError("Authentification requise.")

    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    headers.setdefault("Accept", "application/json")

    try:
        response = requests.request(
            method,
            _url(path),
            headers=headers,
            timeout=120,
            **kwargs,
        )

        if response.status_code == 401:
            if not refresh_access_token():
                raise APIError("Session expirée. Veuillez vous reconnecter.")

            headers["Authorization"] = (
                f"Bearer {st.session_state['access_token']}"
            )
            response = requests.request(
                method,
                _url(path),
                headers=headers,
                timeout=120,
                **kwargs,
            )

        response.raise_for_status()

        if response.status_code == 204:
            return None

        return response.json()

    except requests.HTTPError as exc:
        detail = exc.response.text[:500] if exc.response is not None else str(exc)
        raise APIError(f"Erreur HTTP : {detail}") from exc
    except requests.RequestException as exc:
        raise APIError(f"API inaccessible : {exc}") from exc


def get_collection(endpoint, params=None, fetch_all=False):
    """Lit une collection REST avec gestion de la pagination DRF."""
    path = f"api/v1/{endpoint.strip('/')}/"
    data = api_request("GET", path, params=params)

    if not fetch_all or not isinstance(data, dict):
        return data

    results = list(data.get("results", []))
    next_url = data.get("next")

    while next_url:
        token = st.session_state.get("access_token")
        headers = {"Authorization": f"Bearer {token}"}

        response = requests.get(next_url, headers=headers, timeout=15)

        if response.status_code == 401:
            if not refresh_access_token():
                raise APIError("Session expirée.")

            headers["Authorization"] = (
                f"Bearer {st.session_state['access_token']}"
            )
            response = requests.get(next_url, headers=headers, timeout=15)

        try:
            response.raise_for_status()
            page = response.json()
        except requests.RequestException as exc:
            raise APIError(f"Erreur de pagination : {exc}") from exc

        results.extend(page.get("results", []))
        next_url = page.get("next")

    return results


def get_cooperatives(params=None):
    return get_collection("cooperatives", params=params)


def get_telemetry(params=None):
    return get_collection("telemetry", params=params)


def get_anomalies(params=None):
    return get_collection("anomalies", params=params)


def get_zk_receipts(params=None):
    return get_collection("zk-receipts", params=params)


def create_agent_run(payload):
    """Lance une exécution de l'agent via l'API REST."""
    return api_request(
        "POST",
        "api/v1/agent-runs/",
        json=payload,
    )


def get_agent_run(execution_id):
    """Récupère une exécution agent par son identifiant."""
    return api_request(
        "GET",
        f"api/v1/agent-runs/{execution_id}/",
    )
def get_agent_runs():
    """Récupère l'historique complet des exécutions de l'agent."""
    return get_collection("agent-runs", fetch_all=True)

def send_darja_to_n8n(payload):
    """Envoie une demande Darja à n8n Flow B et récupère le résultat."""
    webhook_url = os.getenv("N8N_DARJA_WEBHOOK_URL", "").strip()

    if not webhook_url:
        raise APIError("URL du webhook Darja n8n non configurée.")

    try:
        response = requests.post(
            webhook_url,
            json={
                "text": payload["darja_input"],
                "node_code": payload["node_code"],
                "moisture_pct": payload["moisture_pct"],
                "temp_c": payload["temp_c"],
                "flow_l_min": payload["flow_l_min"],
            },
            timeout=130,
        )
        response.raise_for_status()
        return response.json()

    except requests.HTTPError as exc:
        detail = exc.response.text[:500] if exc.response is not None else str(exc)
        raise APIError(f"Erreur n8n HTTP : {detail}") from exc
    except requests.RequestException as exc:
        raise APIError(f"Impossible de contacter n8n : {exc}") from exc
    except ValueError as exc:
        raise APIError("n8n a retourné une réponse JSON invalide.") from exc