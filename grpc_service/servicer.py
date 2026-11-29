"""Logique d'ingestion gRPC : vérification HMAC, validation, écriture en base,
puis détection d'anomalies par le moteur ML (un événement par nœud)."""
import hashlib
import hmac
import logging
import os
import uuid
from collections import defaultdict
from datetime import timezone as dt_timezone

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from grpc_service import tunisovereign_pb2 as pb
from grpc_service import tunisovereign_pb2_grpc as pb_grpc
from tunisovereign_core.ml.constants import MOISTURE_THRESHOLD_PCT
from tunisovereign_core.ml.engine import analyze_series
from tunisovereign_core.models import (
    AnomalyAndForecastEvent, ResourceNodePlot, TelemetryReading,
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


def _secret() -> bytes:
    return os.getenv("GRPC_HMAC_SECRET", "tunisovereign-hmac").encode("utf-8")


def sign_packet(node_code, governorate, metric_type, value, iso_ts) -> str:
    payload = f"{node_code}|{governorate}|{metric_type}|{value:.2f}|{iso_ts}"
    return hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _threshold_only(values) -> dict:
    """Repli si le moteur ML plante : seul le seuil d'humidité décide."""
    lowest = min(values)
    below = lowest < MOISTURE_THRESHOLD_PCT
    return {
        "is_anomaly": below,
        "severity": ("CRITICAL" if lowest < MOISTURE_THRESHOLD_PCT * 0.7 else "MEDIUM") if below else "none",
        "score": 0.0,
        "method": "threshold",
        "forecasted_deficit_24h": round(max(0.0, MOISTURE_THRESHOLD_PCT - lowest), 2),
    }


class TelemetryIngestServicer(pb_grpc.TelemetryIngestServiceServicer):

    def StreamTelemetry(self, request_iterator, context):
        accepted = rejected = 0
        nodes, batch = {}, []
        series = defaultdict(list)  # node_code -> [(timestamp, humidité)]
        valid_metrics = set(TelemetryReading.MetricType.values)
        try:
            for p in request_iterator:
                expected = sign_packet(p.node_code, p.governorate, p.metric_type, p.value, p.iso_timestamp)
                ts = parse_datetime(p.iso_timestamp)
                if (not hmac.compare_digest(expected, p.signature_hmac)
                        or ts is None or p.metric_type not in valid_metrics):
                    rejected += 1
                    continue
                if timezone.is_naive(ts):
                    ts = timezone.make_aware(ts, dt_timezone.utc)

                if p.node_code not in nodes:
                    nodes[p.node_code] = ResourceNodePlot.objects.filter(node_code=p.node_code).first()
                node = nodes[p.node_code]
                if node is None:
                    rejected += 1
                    continue

                batch.append(TelemetryReading(
                    node=node, timestamp=ts, metric_type=p.metric_type,
                    value=p.value, ingestion_protocol=TelemetryReading.Protocol.GRPC,
                ))
                accepted += 1
                if p.metric_type == TelemetryReading.MetricType.SOIL_MOISTURE:
                    series[p.node_code].append((ts, p.value))

                if len(batch) >= BATCH_SIZE:
                    TelemetryReading.objects.bulk_create(batch)
                    batch.clear()
            if batch:
                TelemetryReading.objects.bulk_create(batch)

            anomaly, thread_id = self._detect_anomalies(nodes, series)
        finally:
            nodes.clear()

        return pb.IngestAck(accepted_count=accepted, rejected_count=rejected,
                            anomaly_triggered=anomaly, agent_thread_id=thread_id)

    def _detect_anomalies(self, nodes, series):
        """Analyse la série d'humidité de chaque nœud et crée UN événement par
        nœud anormal (pas un par mesure). Retourne (anomalie ?, identifiant de thread)."""
        anomaly, thread_id = False, ""
        for node_code, points in series.items():
            points.sort(key=lambda point: point[0])
            values = [value for _, value in points]
            try:
                result = analyze_series(values)
            except Exception:
                logger.exception("Moteur ML en échec pour le nœud %s, repli sur le seuil", node_code)
                result = _threshold_only(values)
            if not result["is_anomaly"] or result["severity"] == "none":
                continue
            AnomalyAndForecastEvent.objects.create(
                node=nodes[node_code],
                anomaly_type=result["method"],
                severity=result["severity"],
                isolation_forest_score=result["score"],
                forecasted_deficit_24h=result["forecasted_deficit_24h"],
            )
            anomaly = True
            thread_id = thread_id or f"grpc-auto-{node_code}-{uuid.uuid4().hex[:8]}"
        return anomaly, thread_id

    def TriggerUrgentAudit(self, request, context):
        # Branchement réel sur l'agent LangGraph : semaine 3.
        return pb.AuditResponse(status="QUEUED", tx_hash="")
