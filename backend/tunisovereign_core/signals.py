"""Declenche les webhooks n8n quand une anomalie CRITICAL ou un recu ancre est cree.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import n8n_webhooks
from .models import AnomalyAndForecastEvent, OnChainZKReceipt

logger = logging.getLogger(__name__)


def _notify_after_commit(event_type, build_payload, instance):
    """Envoie apres le commit de la transaction ; ne propage jamais d'erreur."""
    def send():
        try:
            n8n_webhooks.send_event(event_type, build_payload(instance))
        except Exception:
            logger.exception("Preparation du webhook n8n '%s' impossible (ignore)", event_type)

    transaction.on_commit(send)


@receiver(post_save, sender=AnomalyAndForecastEvent)
def on_anomaly_saved(sender, instance, created, **kwargs):
    if created and instance.severity == AnomalyAndForecastEvent.Severity.CRITICAL:
        _notify_after_commit("critical_anomaly", n8n_webhooks.anomaly_payload, instance)


@receiver(post_save, sender=OnChainZKReceipt)
def on_receipt_saved(sender, instance, created, **kwargs):
    if created:
        _notify_after_commit("anchored_receipt", n8n_webhooks.receipt_payload, instance)
