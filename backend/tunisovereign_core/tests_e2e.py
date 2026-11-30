"""Test de bout en bout de la semaine 2 :
simulateur -> gRPC -> moteur ML -> base -> REST, GraphQL, outil MCP, agent."""
import sys
from datetime import datetime
from pathlib import Path

from django.core.management import call_command
from django.test import TransactionTestCase
from rest_framework.test import APIClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.langgraph_agent import run_sovereign_agent_loop  # noqa: E402
from grpc_service import tunisovereign_pb2 as pb  # noqa: E402
from grpc_service.servicer import TelemetryIngestServicer, _secret  # noqa: E402
from mcp_server.tunisovereign_mcp import get_recent_anomalies  # noqa: E402
from simulator.tunisian_simulator import generate  # noqa: E402

from .api_rest import SovereignTokenObtainPairSerializer  # noqa: E402
from .models import (  # noqa: E402
    AnomalyAndForecastEvent, ResourceNodePlot, StakeholderUser, TelemetryReading,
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

    def test_agent_loop_still_works(self):
        state = {
            "thread_id": self.ack.agent_thread_id,
            "node_code": KAS,
            "darja_input": "Ya khouya fi Kasserine el sonda habtet 28% wel skhana 37 darja, lazmenna maa urgent!",
            "moisture_pct": 28.4, "temp_c": 37.2, "flow_l_min": 182.0,
            "parsed_intent": {}, "anomaly_report": {}, "mcp_allocation": {},
            "zk_receipt": {}, "skills_trace": [], "final_explanation": "",
        }
        out = run_sovereign_agent_loop(state)
        self.assertEqual(len(out["skills_trace"]), 4)
        self.assertIn("within_quota", out["mcp_allocation"])
        self.assertTrue(out["zk_receipt"]["tx_hash"])
