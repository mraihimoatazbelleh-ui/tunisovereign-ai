"""Tests de bout en bout des semaines 2 et 3 :
simulateur -> gRPC -> moteur ML -> base -> REST, GraphQL, outil MCP, agent.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import sys
from datetime import datetime
from pathlib import Path

from django.core.management import call_command
from django.test import TransactionTestCase
from rest_framework.test import APIClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from grpc_service import tunisovereign_pb2 as pb  # noqa: E402
from grpc_service.servicer import TelemetryIngestServicer, _secret  # noqa: E402
from mcp_server.tunisovereign_mcp import get_recent_anomalies  # noqa: E402
from simulator.tunisian_simulator import generate  # noqa: E402

from .api_rest import SovereignTokenObtainPairSerializer  # noqa: E402
from .models import (  # noqa: E402
    AgentLoopExecution, AnomalyAndForecastEvent, OnChainZKReceipt,
    ResourceNodePlot, StakeholderUser, TelemetryReading,
)

KAS = "KAS-SBEITLA-PLOT-04"
# Début fixe : le jeu de données est identique à chaque exécution du test.
START = datetime.fromisoformat("2026-11-25T00:00:00+00:00")


class EndToEndWeek2Test(TransactionTestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.auditor = StakeholderUser.objects.get(username="auditor_gafsa")
        packets = [pb.TelemetryPacket(**p) for p in generate(
            hours=24, anomaly_hour=14, seed=42, secret=_secret().decode(), start=START)]
        self.ack = TelemetryIngestServicer().StreamTelemetry(iter(packets), None)

    def test_ingestion_and_ml_detection(self):
        self.assertEqual((self.ack.accepted_count, self.ack.rejected_count), (216, 0))
        self.assertEqual(
            TelemetryReading.objects.filter(ingestion_protocol="gRPC").count(), 216)
        self.assertTrue(self.ack.anomaly_triggered)
        self.assertTrue(self.ack.agent_thread_id.startswith(f"grpc-auto-{KAS}"))
        # Un seul événement pour le nœud où l'anomalie a été injectée.
        self.assertEqual(AnomalyAndForecastEvent.objects.filter(node__node_code=KAS).count(), 1)

    def test_events_are_readable_through_rest(self):
        client = APIClient()
        client.force_authenticate(self.auditor)
        response = client.get("/api/v1/anomalies/")
        self.assertEqual(response.status_code, 200)
        kas_id = ResourceNodePlot.objects.get(node_code=KAS).id
        self.assertIn(kas_id, {row["node"] for row in response.json()["results"]})

    def test_events_are_readable_through_graphql(self):
        token = SovereignTokenObtainPairSerializer.get_token(self.auditor).access_token
        query = "{ cooperatives { nodes { nodeCode anomalies { severity anomalyType } } } }"
        response = self.client.post(
            "/graphql/", {"query": query}, content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}")
        body = response.json()
        self.assertNotIn("errors", body)
        nodes = [n for coop in body["data"]["cooperatives"] for n in coop["nodes"]]
        kas = next(n for n in nodes if n["nodeCode"] == KAS)
        self.assertEqual(len(kas["anomalies"]), 1)

    def test_events_are_readable_through_mcp_tool(self):
        result = get_recent_anomalies(governorate="Kasserine", limit=5)
        self.assertGreaterEqual(result["count"], 1)
        self.assertEqual(result["anomalies"][0]["node_code"], KAS)

    def test_automatic_agent_execution_is_persisted(self):
        execution = AgentLoopExecution.objects.filter(
            thread_id=self.ack.agent_thread_id
        ).first()

        self.assertIsNotNone(
            execution,
            "gRPC doit d?clencher automatiquement et enregistrer l'agent."
        )
        self.assertEqual(execution.trigger_source, "ANOMALY_ALERT")
        self.assertEqual(execution.node.node_code, KAS)

        receipt = OnChainZKReceipt.objects.filter(
            agent_execution=execution
        ).first()

        self.assertIsNotNone(
            receipt,
            "L'ex?cution automatique doit produire un re?u ZK."
        )
        self.assertTrue(receipt.tx_hash)
        self.assertTrue(receipt.zk_commitment_hash)

    def test_agent_execution_and_receipt_are_readable_through_rest(self):
        execution = AgentLoopExecution.objects.get(
            thread_id=self.ack.agent_thread_id
        )

        client = APIClient()
        client.force_authenticate(self.auditor)
        response = client.get(f"/api/v1/agent-runs/{execution.pk}/")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["thread_id"], self.ack.agent_thread_id)
        self.assertIsNotNone(body["zk_receipt"])
        self.assertTrue(body["zk_receipt"]["tx_hash"])

    def test_agent_execution_and_receipt_are_readable_through_graphql(self):
        token = SovereignTokenObtainPairSerializer.get_token(
            self.auditor
        ).access_token

        query = """
        {
            cooperatives {
                nodes {
                    nodeCode
                    executions { threadId finalRecommendation }
                    receipts { txHash }
                }
            }
        }
        """

        response = self.client.post(
            "/graphql/",
            {"query": query},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertNotIn("errors", body)

        nodes = [
            node
            for coop in body["data"]["cooperatives"]
            for node in coop["nodes"]
        ]
        kas = next(node for node in nodes if node["nodeCode"] == KAS)

        executions = kas["executions"]
        self.assertTrue(executions)
        self.assertTrue(
            any(
                item["threadId"] == self.ack.agent_thread_id
                for item in executions
            )
        )

        receipts = kas["receipts"]
        self.assertTrue(receipts)
        self.assertTrue(all(item["txHash"] for item in receipts))
