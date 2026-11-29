import math
from unittest.mock import patch

from django.test import TestCase

from grpc_service import tunisovereign_pb2 as pb
from grpc_service.servicer import TelemetryIngestServicer, sign_packet
from tunisovereign_core.ml.constants import MOISTURE_THRESHOLD_PCT
from tunisovereign_core.models import (
    AnomalyAndForecastEvent, CooperativeUnit, ResourceNodePlot, StakeholderUser,
    TelemetryReading,
)

TS = "2026-11-25T10:00:00+00:00"


def packet(node="TEST-NODE-1", metric="MOISTURE", value=50.0, sig=None, gov="Kasserine"):
    return pb.TelemetryPacket(
        node_code=node, governorate=gov, metric_type=metric, value=value,
        iso_timestamp=TS, signature_hmac=sig or sign_packet(node, gov, metric, value, TS),
    )


class StreamTelemetryTests(TestCase):
    def setUp(self):
        owner = StakeholderUser.objects.create_user(username="t_owner", password="x12345678")
        coop = CooperativeUnit.objects.create(name="Coop Test", governorate="Kasserine", daily_quota_limit=1000)
        ResourceNodePlot.objects.create(coop=coop, owner=owner, node_code="TEST-NODE-1", crop_or_sector_type="Olive")
        self.servicer = TelemetryIngestServicer()

    def call(self, *packets):
        return self.servicer.StreamTelemetry(iter(packets), None)

    def test_valid_packet_is_saved_as_grpc(self):
        ack = self.call(packet())
        self.assertEqual((ack.accepted_count, ack.rejected_count), (1, 0))
        self.assertEqual(TelemetryReading.objects.filter(ingestion_protocol="gRPC").count(), 1)

    def test_bad_signature_is_rejected(self):
        ack = self.call(packet(sig="bad"))
        self.assertEqual((ack.accepted_count, ack.rejected_count), (0, 1))
        self.assertEqual(TelemetryReading.objects.count(), 0)

    def test_unknown_node_is_rejected(self):
        ack = self.call(packet(node="UNKNOWN"))
        self.assertEqual(ack.rejected_count, 1)

    def test_invalid_metric_is_rejected(self):
        ack = self.call(packet(metric="BANANA"))
        self.assertEqual(ack.rejected_count, 1)

    def test_low_moisture_triggers_anomaly(self):
        ack = self.call(packet(value=20.0))
        self.assertTrue(ack.anomaly_triggered)
        self.assertTrue(ack.agent_thread_id.startswith("grpc-auto-"))

    def test_normal_moisture_no_anomaly(self):
        self.assertFalse(self.call(packet(value=50.0)).anomaly_triggered)

    def test_naive_timestamp_is_accepted(self):
        naive_ts = "2026-11-25T10:00:00"  # sans fuseau
        p = pb.TelemetryPacket(
            node_code="TEST-NODE-1", governorate="Kasserine",
            metric_type="MOISTURE", value=50.0, iso_timestamp=naive_ts,
            signature_hmac=sign_packet("TEST-NODE-1", "Kasserine", "MOISTURE", 50.0, naive_ts),
        )
        ack = self.call(p)
        self.assertEqual((ack.accepted_count, ack.rejected_count), (1, 0))
        self.assertTrue(TelemetryReading.objects.get().timestamp.tzinfo is not None)    


def packet_at(hour, value, node="TEST-NODE-1", gov="Kasserine"):
    """Paquet d'humidité à l'heure donnée (permet de construire une série)."""
    ts = f"2026-11-25T{hour:02d}:00:00+00:00"
    return pb.TelemetryPacket(
        node_code=node, governorate=gov, metric_type="MOISTURE", value=value,
        iso_timestamp=ts, signature_hmac=sign_packet(node, gov, "MOISTURE", value, ts),
    )


class MlIntegrationTests(TestCase):
    """Le serveur appelle le moteur ML après l'écriture en base (bloc D1)."""

    def setUp(self):
        owner = StakeholderUser.objects.create_user(username="ml_owner", password="x12345678")
        coop = CooperativeUnit.objects.create(name="Coop ML", governorate="Kasserine", daily_quota_limit=1000)
        self.node = ResourceNodePlot.objects.create(
            coop=coop, owner=owner, node_code="TEST-NODE-1", crop_or_sector_type="Olive")
        self.servicer = TelemetryIngestServicer()

    def stream(self, values):
        packets = [packet_at(h, v) for h, v in enumerate(values)]
        return self.servicer.StreamTelemetry(iter(packets), None)

    def test_drop_in_series_creates_one_event_for_the_node(self):
        values = [50 + math.sin(i) for i in range(21)] + [22.0, 21.5, 22.5]
        ack = self.stream(values)
        self.assertTrue(ack.anomaly_triggered)
        # Un seul événement pour le nœud, pas un par mesure anormale.
        events = AnomalyAndForecastEvent.objects.filter(node=self.node)
        self.assertEqual(events.count(), 1)
        event = events.get()
        self.assertIn(event.severity, AnomalyAndForecastEvent.Severity.values)
        self.assertIn("threshold", event.anomaly_type)
        self.assertGreaterEqual(event.forecasted_deficit_24h, 0.0)

    def test_normal_series_creates_no_event(self):
        values = [50 + math.sin(i) for i in range(24)]
        ack = self.stream(values)
        self.assertFalse(ack.anomaly_triggered)
        self.assertEqual(AnomalyAndForecastEvent.objects.count(), 0)

    def test_threshold_comes_from_ml_constants(self):
        just_below = MOISTURE_THRESHOLD_PCT - 0.5
        just_above = MOISTURE_THRESHOLD_PCT + 1.0
        self.assertTrue(self.stream([just_below]).anomaly_triggered)
        AnomalyAndForecastEvent.objects.all().delete()
        self.assertFalse(self.stream([just_above]).anomaly_triggered)

    def test_ml_failure_falls_back_to_threshold(self):
        with patch("grpc_service.servicer.analyze_series", side_effect=RuntimeError("boom")):
            with self.assertLogs("grpc_service.servicer", level="ERROR"):
                ack = self.stream([20.0])
        self.assertTrue(ack.anomaly_triggered)
        self.assertEqual(AnomalyAndForecastEvent.objects.get().anomaly_type, "threshold")
        # Les mesures restent enregistrées malgré la panne du moteur.
        self.assertEqual(TelemetryReading.objects.count(), 1)
