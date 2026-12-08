"""Tests du flux temps reel SSE (nouvelles anomalies et executions d'agent).

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import time

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from tunisovereign_core.models import (
    AgentLoopExecution, AnomalyAndForecastEvent, ResourceNodePlot,
)

URL = "/api/v1/events/stream/"


def parse_events(text):
    """Texte SSE -> liste de (nom, donnees JSON). Ignore retry et les ': ping'."""
    events = []
    for block in text.split("\n\n"):
        name = data = None
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if name:
            events.append((name, data))
    return events


class StreamTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        User = get_user_model()
        cls.auditor = User.objects.get(username="auditor_gafsa")
        cls.farmer = User.objects.get(username="farmer_kasserine")
        cls.node = ResourceNodePlot.objects.get(node_code="KAS-SBEITLA-PLOT-04")

    def open(self, user=None, **params):
        client = APIClient()
        if user is not False:
            client.force_authenticate(user or self.auditor)
        params.setdefault("max_seconds", 0.3)
        params.setdefault("interval", 0.02)
        return client.get(URL, params, HTTP_ACCEPT="text/event-stream")

    def text(self, response):
        return b"".join(response.streaming_content).decode()

    def make_anomaly(self, severity="CRITICAL"):
        return AnomalyAndForecastEvent.objects.create(
            node=self.node, anomaly_type="threshold", severity=severity,
            isolation_forest_score=0.8, forecasted_deficit_24h=12.5)

    def make_run(self, recommendation=""):
        return AgentLoopExecution.objects.create(
            thread_id=f"sse-{time.monotonic_ns()}", node=self.node, darja_transcript="fi Kasserine urgent",
            parsed_intent_json={}, mcp_tools_invoked=[], skills_executed=["DarjaDialectParserSkill"],
            final_recommendation=recommendation, confidence_score=0.5)

    # ------------------------------------------------------------ acces et format
    def test_authentication_is_required(self):
        self.assertEqual(self.open(user=False).status_code, 401)

    def test_coop_member_is_forbidden(self):
        self.assertEqual(self.open(user=self.farmer).status_code, 403)

    def test_stream_headers(self):
        response = self.open()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/event-stream"))
        self.assertEqual(response["Cache-Control"], "no-cache")
        self.assertEqual(response["X-Accel-Buffering"], "no")
        text = self.text(response)
        self.assertTrue(text.startswith("retry: 2000"))
        names = [name for name, _ in parse_events(text)]
        self.assertEqual(names[0], "hello")

    def test_invalid_parameters_are_rejected(self):
        self.assertEqual(self.open(since_anomaly="abc").status_code, 400)
        self.assertEqual(self.open(pending="1,x").status_code, 400)

    def test_stream_ends_after_max_seconds(self):
        started = time.monotonic()
        self.text(self.open(max_seconds=0.3))
        self.assertLess(time.monotonic() - started, 2.0)

    # ------------------------------------------------------------ anomalies
    def test_default_connection_only_sends_new_events(self):
        self.make_anomaly()  # deja en base : ne doit pas etre renvoyee
        events = parse_events(self.text(self.open()))
        self.assertEqual([name for name, _ in events], ["hello"])
        self.assertGreater(events[0][1]["last_anomaly_id"], 0)

    def test_since_zero_replays_existing_anomalies(self):
        anomaly = self.make_anomaly("CRITICAL")
        events = parse_events(self.text(self.open(since_anomaly=0)))
        sent = [data for name, data in events if name == "anomaly"]
        self.assertIn(anomaly.id, [item["id"] for item in sent])
        item = next(i for i in sent if i["id"] == anomaly.id)
        self.assertEqual(item["severity"], "CRITICAL")
        self.assertEqual(item["node_code"], "KAS-SBEITLA-PLOT-04")
        self.assertEqual(item["governorate"], "Kasserine")

    def test_anomaly_created_during_the_stream_is_pushed(self):
        chunks = iter(self.open(max_seconds=5).streaming_content)
        for _ in range(2):          # retry puis hello
            next(chunks)
        anomaly = self.make_anomaly("MEDIUM")
        for _ in range(50):
            chunk = next(chunks).decode()
            if "event: anomaly" in chunk:
                name, data = parse_events(chunk)[0]
                self.assertEqual(data["id"], anomaly.id)
                self.assertEqual(data["severity"], "MEDIUM")
                return
        self.fail("l'anomalie injectee n'a pas ete envoyee")

    # ------------------------------------------------------------ executions d'agent
    def test_run_is_sent_when_created_then_again_when_finished(self):
        chunks = iter(self.open(max_seconds=5).streaming_content)
        for _ in range(2):
            next(chunks)
        run = self.make_run(recommendation="")  # cree, pas encore termine
        seen = []
        for _ in range(50):
            chunk = next(chunks).decode()
            if "event: agent_run" in chunk:
                seen.append(parse_events(chunk)[0][1])
                break
        self.assertEqual(seen[0]["id"], run.id)
        self.assertEqual(seen[0]["agent_status"], "RUNNING")

        run.final_recommendation = "Terminé."
        run.save()
        for _ in range(50):
            chunk = next(chunks).decode()
            if "event: agent_run" in chunk:
                done = parse_events(chunk)[0][1]
                self.assertEqual(done["id"], run.id)
                self.assertEqual(done["final_explanation"], "Terminé.")
                self.assertNotEqual(done["agent_status"], "RUNNING")
                return
        self.fail("la fin de l'execution n'a pas ete envoyee")

    def test_pending_run_finished_between_connections_is_sent(self):
        run = self.make_run(recommendation="Terminé.")
        events = parse_events(self.text(self.open(since_run=run.id, pending=str(run.id))))
        runs = [data for name, data in events if name == "agent_run"]
        self.assertEqual([r["id"] for r in runs], [run.id])

    def test_unfinished_pending_run_is_not_resent(self):
        run = self.make_run(recommendation="")
        events = parse_events(self.text(self.open(since_run=run.id, pending=str(run.id))))
        self.assertEqual([n for n, _ in events if n == "agent_run"], [])
