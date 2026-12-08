"""Webhooks sortants Django -> n8n (anomalie CRITICAL, recu ancre).

- N8N_WEBHOOK_URL absent ou vide : aucun envoi (comportement par defaut, tests inclus).
- Un echec de n8n n'interrompt JAMAIS l'ingestion : l'envoi part dans un thread, avec un
  delai court, et toute erreur est seulement journalisee.
- N8N_WEBHOOK_SECRET (optionnel) est envoye dans l'en-tete X-Tunisovereign-Secret.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import logging
import os
import threading
import urllib.request

from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3
ASYNC_SEND = True  # les tests le passent a False pour envoyer dans le thread courant


def webhook_url():
    return os.environ.get("N8N_WEBHOOK_URL", "").strip()


def post_json(url, payload):
    """POST JSON bloquant (leve une exception en cas d'echec)."""
    headers = {"Content-Type": "application/json"}
    secret = os.environ.get("N8N_WEBHOOK_SECRET", "").strip()
    if secret:
        headers["X-Tunisovereign-Secret"] = secret
    request = urllib.request.Request(
        url, data=json.dumps(payload, cls=DjangoJSONEncoder).encode("utf-8"),
        headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        response.read()


def send_event(event_type, data):
    """Envoie {"event", "sent_at", "data"} a n8n. Renvoie False si rien n'est configure.
    Ne leve jamais d'exception."""
    url = webhook_url()
    if not url:
        return False
    payload = {"event": event_type, "sent_at": timezone.now().isoformat(), "data": data}

    def work():
        try:
            post_json(url, payload)
        except Exception as exc:  # n8n eteint, delai, 4xx/5xx... : on journalise et on continue
            logger.warning("Webhook n8n '%s' non delivre (ignore) : %s", event_type, exc)

    if ASYNC_SEND:
        threading.Thread(target=work, name="n8n-webhook", daemon=True).start()
    else:
        work()
    return True


def anomaly_payload(anomaly):
    return {
        "anomaly_id": anomaly.id,
        "node_code": anomaly.node.node_code,
        "governorate": anomaly.node.coop.governorate,
        "severity": anomaly.severity,
        "anomaly_type": anomaly.anomaly_type,
        "score": anomaly.isolation_forest_score,
        "forecasted_deficit_24h": anomaly.forecasted_deficit_24h,
        "detected_at": anomaly.detected_at,
    }


def receipt_payload(receipt):
    execution = receipt.agent_execution
    public = receipt.public_inputs_json or {}
    return {
        "receipt_id": receipt.id,
        "execution_id": execution.id,
        "thread_id": execution.thread_id,
        "node_code": execution.node.node_code if execution.node_id else None,
        "governorate": public.get("governorate"),
        "approved_units": public.get("approved_units"),
        "max_quota": public.get("max_quota"),
        "tx_hash": receipt.tx_hash,
        "zk_commitment_hash": receipt.zk_commitment_hash,
        "block_number": receipt.block_number,
        "network": receipt.network_name,
        "is_verified_on_chain": receipt.is_verified_on_chain,
        "simulated": not receipt.is_verified_on_chain,
    }
