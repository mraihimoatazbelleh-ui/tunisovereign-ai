"""Client SSE du dashboard : lit /api/v1/events/stream/ par courtes connexions.

Fichier de la personne C : api_client.py (personne B) n'est pas modifie.
Aucune dependance a Streamlit, pour pouvoir etre teste seul.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import os

import requests

API_BASE_URL = os.getenv("TUNISOVEREIGN_API_URL", "http://127.0.0.1:8000").rstrip("/") + "/"
STREAM_PATH = "api/v1/events/stream/"


class LiveAuthError(Exception):
    """Jeton refuse (401) : l'appelant peut le renouveler puis reessayer."""


class LiveError(Exception):
    """Flux injoignable ou refuse."""


def parse_sse_lines(lines):
    """Lignes SSE -> generateur de (nom_evenement, donnees). Ignore retry et ': ping'."""
    name, data = None, []
    for line in lines:
        if line is None:
            continue
        if line == "":
            if name and data:
                yield name, json.loads("\n".join(data))
            name, data = None, []
        elif line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())


def new_state():
    return {"since_anomaly": None, "since_run": None, "pending": []}


def apply_event(state, name, data):
    """Met a jour les marqueurs (ce qu'on a deja vu) d'apres un evenement recu."""
    if name == "hello":
        if state["since_anomaly"] is None:
            state["since_anomaly"] = data["last_anomaly_id"]
        if state["since_run"] is None:
            state["since_run"] = data["last_run_id"]
    elif name == "anomaly":
        state["since_anomaly"] = max(state["since_anomaly"] or 0, data["id"])
    elif name == "agent_run":
        state["since_run"] = max(state["since_run"] or 0, data["id"])
        if data.get("agent_status") == "RUNNING":
            if data["id"] not in state["pending"]:
                state["pending"].append(data["id"])
        elif data["id"] in state["pending"]:
            state["pending"].remove(data["id"])
    return state


def fetch_events(token, state, seconds=1.0, base_url=None):
    """Ouvre le flux `seconds` secondes. Renvoie la liste des evenements (nom, donnees)
    et met `state` a jour. Leve LiveAuthError (401) ou LiveError."""
    params = {"max_seconds": seconds, "interval": 0.25}
    if state["since_anomaly"] is not None:
        params["since_anomaly"] = state["since_anomaly"]
    if state["since_run"] is not None:
        params["since_run"] = state["since_run"]
    if state["pending"]:
        params["pending"] = ",".join(str(i) for i in state["pending"])
    url = (base_url or API_BASE_URL).rstrip("/") + "/" + STREAM_PATH
    try:
        with requests.get(url, params=params, stream=True, timeout=(3, seconds + 5),
                          headers={"Authorization": f"Bearer {token}",
                                   "Accept": "text/event-stream"}) as response:
            if response.status_code == 401:
                raise LiveAuthError("Session expiree.")
            response.raise_for_status()
            events = list(parse_sse_lines(response.iter_lines(decode_unicode=True)))
    except requests.RequestException as exc:
        raise LiveError(f"Flux temps reel indisponible : {exc}") from exc
    for name, data in events:
        apply_event(state, name, data)
    return events
