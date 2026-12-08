"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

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

    def test_replayed_packet_in_same_stream_is_rejected(self):
        p = packet()
        ack = self.call(p, p)
        self.assertEqual((ack.accepted_count, ack.rejected_count), (1, 1))
        self.assertEqual(TelemetryReading.objects.count(), 1)

    def test_replayed_packet_in_later_stream_is_rejected(self):
        first_ack = self.call(packet())
        second_ack = self.call(packet())
        self.assertEqual((first_ack.accepted_count, first_ack.rejected_count), (1, 0))
        self.assertEqual((second_ack.accepted_count, second_ack.rejected_count), (0, 1))
        self.assertEqual(TelemetryReading.objects.count(), 1)

    def test_same_timestamp_with_different_metric_is_accepted(self):
        moisture = packet(metric="MOISTURE")
        temperature = packet(metric="TEMP")
        ack = self.call(moisture, temperature)
        self.assertEqual((ack.accepted_count, ack.rejected_count), (2, 0))
        self.assertEqual(TelemetryReading.objects.count(), 2)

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

    def stream(self, values, start_hour=0):
        packets = [
            packet_at(start_hour + h, v)
            for h, v in enumerate(values)
        ]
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
        self.assertFalse(self.stream([just_above], start_hour=1).anomaly_triggered)

    def test_ml_failure_falls_back_to_threshold(self):
        with patch("grpc_service.servicer.analyze_series", side_effect=RuntimeError("boom")):
            with self.assertLogs("grpc_service.servicer", level="ERROR"):
                ack = self.stream([20.0])
        self.assertTrue(ack.anomaly_triggered)
        self.assertEqual(AnomalyAndForecastEvent.objects.get().anomaly_type, "threshold")
        # Les mesures restent enregistrées malgré la panne du moteur.
        self.assertEqual(TelemetryReading.objects.count(), 1)


    def test_medium_anomaly_triggers_agent(self):
        result = {
            "is_anomaly": True,
            "severity": "MEDIUM",
            "method": "test",
            "score": 0.9,
            "forecasted_deficit_24h": 1.0,
        }
        with patch("grpc_service.servicer.analyze_series", return_value=result):
            with patch("grpc_service.servicer.run_agent_for_node") as agent:
                ack = self.stream([50.0])

        self.assertTrue(ack.anomaly_triggered)
        agent.assert_called_once()
        self.assertEqual(agent.call_args.args[1], "ANOMALY_ALERT")
        self.assertTrue(agent.call_args.args[2].startswith("grpc-auto-"))

    def test_critical_anomaly_triggers_agent(self):
        result = {
            "is_anomaly": True,
            "severity": "CRITICAL",
            "method": "test",
            "score": 0.95,
            "forecasted_deficit_24h": 2.0,
        }
        with patch("grpc_service.servicer.analyze_series", return_value=result):
            with patch("grpc_service.servicer.run_agent_for_node") as agent:
                ack = self.stream([50.0])

        self.assertTrue(ack.anomaly_triggered)
        agent.assert_called_once()
        self.assertEqual(agent.call_args.args[1], "ANOMALY_ALERT")

    def test_low_anomaly_does_not_trigger_agent(self):
        result = {
            "is_anomaly": True,
            "severity": "LOW",
            "method": "test",
            "score": 0.5,
            "forecasted_deficit_24h": 0.2,
        }
        with patch("grpc_service.servicer.analyze_series", return_value=result):
            with patch("grpc_service.servicer.run_agent_for_node") as agent:
                ack = self.stream([50.0])

        self.assertTrue(ack.anomaly_triggered)
        agent.assert_not_called()
        self.assertEqual(
            AnomalyAndForecastEvent.objects.get().severity,
            "LOW",
        )

    def test_agent_failure_does_not_block_ingestion(self):
        result = {
            "is_anomaly": True,
            "severity": "MEDIUM",
            "method": "test",
            "score": 0.9,
            "forecasted_deficit_24h": 1.0,
        }
        with patch("grpc_service.servicer.analyze_series", return_value=result):
            with patch(
                "agent.langgraph_agent.run_sovereign_agent_loop",
                side_effect=RuntimeError("agent down"),
            ):
                with self.assertLogs("grpc_service.servicer", level="ERROR"):
                    ack = self.stream([50.0])

        self.assertEqual((ack.accepted_count, ack.rejected_count), (1, 0))
        self.assertEqual(TelemetryReading.objects.count(), 1)
        self.assertEqual(AnomalyAndForecastEvent.objects.count(), 1)

    def test_trigger_urgent_audit_returns_agent_status_and_tx_hash(self):
        with patch(
            "grpc_service.servicer.run_agent_for_node",
            return_value={
                "status": "COMPLETED",
                "zk_receipt": {"tx_hash": "0xabc123"},
            },
        ) as agent:
            response = self.servicer.TriggerUrgentAudit(
                pb.AuditRequest(
                    node_code=self.node.node_code,
                    reason="Manual test",
                ),
                None,
            )

        self.assertEqual(response.status, "COMPLETED")
        self.assertEqual(response.tx_hash, "0xabc123")
        agent.assert_called_once()
        self.assertEqual(agent.call_args.args[1], "MANUAL")
        self.assertTrue(agent.call_args.args[2].startswith("grpc-audit-"))

    def test_trigger_urgent_audit_returns_failed_when_agent_fails(self):
        with patch(
            "grpc_service.servicer.run_agent_for_node",
            return_value=None,
        ) as agent:
            response = self.servicer.TriggerUrgentAudit(
                pb.AuditRequest(
                    node_code=self.node.node_code,
                    reason="Failure test",
                ),
                None,
            )

        self.assertEqual(response.status, "FAILED")
        self.assertEqual(response.tx_hash, "")
        agent.assert_called_once()
