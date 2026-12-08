"""Tests des webhooks n8n : envoi sortant, declenchement, entree Darja et fichier du workflow.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import os
import sys
import time
import urllib.error
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.langgraph_agent import run_sovereign_agent_loop  # noqa: E402
from tunisovereign_core import n8n_webhooks  # noqa: E402
from tunisovereign_core.models import AnomalyAndForecastEvent, ResourceNodePlot  # noqa: E402

WORKFLOW = ROOT / "workflows" / "tunisovereign_n8n_realtime_workflow.json"
NODE = "KAS-SBEITLA-PLOT-04"


class SenderTests(SimpleTestCase):
    def test_nothing_is_sent_without_url(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""}), \
                patch.object(n8n_webhooks, "post_json") as post:
            self.assertFalse(n8n_webhooks.send_event("critical_anomaly", {"a": 1}))
        post.assert_not_called()

    def test_event_is_posted_with_envelope(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "http://n8n.test/hook"}), \
                patch.object(n8n_webhooks, "ASYNC_SEND", False), \
                patch.object(n8n_webhooks, "post_json") as post:
            self.assertTrue(n8n_webhooks.send_event("critical_anomaly", {"node_code": NODE}))
        url, payload = post.call_args.args
        self.assertEqual(url, "http://n8n.test/hook")
        self.assertEqual(payload["event"], "critical_anomaly")
        self.assertEqual(payload["data"], {"node_code": NODE})
        self.assertIn("sent_at", payload)

    def test_http_request_has_timeout_json_body_and_secret(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_SECRET": "s3cret"}), \
                patch("tunisovereign_core.n8n_webhooks.urllib.request.urlopen") as urlopen:
            n8n_webhooks.post_json("http://n8n.test/hook", {"event": "x", "data": {}})
        request = urlopen.call_args.args[0]
        self.assertEqual(urlopen.call_args.kwargs["timeout"], n8n_webhooks.TIMEOUT_SECONDS)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(request.get_header("X-tunisovereign-secret"), "s3cret")
        self.assertEqual(json.loads(request.data)["event"], "x")

    def test_n8n_failure_is_logged_not_raised(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "http://n8n.test/hook"}), \
                patch.object(n8n_webhooks, "ASYNC_SEND", False), \
                patch.object(n8n_webhooks, "post_json", side_effect=urllib.error.URLError("down")):
            with self.assertLogs("tunisovereign_core.n8n_webhooks", level="WARNING") as logs:
                self.assertTrue(n8n_webhooks.send_event("critical_anomaly", {}))
        self.assertIn("non delivre", logs.output[0])

    def test_unreachable_server_never_raises(self):
        # Port ferme en local : vraie erreur de connexion, aucun reseau externe.
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "http://127.0.0.1:9/hook"}), \
                patch.object(n8n_webhooks, "ASYNC_SEND", False), \
                self.assertLogs("tunisovereign_core.n8n_webhooks", level="WARNING"):
            started = time.monotonic()
            self.assertTrue(n8n_webhooks.send_event("critical_anomaly", {}))
        self.assertLess(time.monotonic() - started, 5)

    def test_sending_does_not_block_the_caller(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "http://n8n.test/hook"}), \
                patch.object(n8n_webhooks, "post_json", side_effect=lambda *a: time.sleep(1.0)):
            started = time.monotonic()
            n8n_webhooks.send_event("critical_anomaly", {})
        self.assertLess(time.monotonic() - started, 0.5)


class SignalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.node = ResourceNodePlot.objects.get(node_code=NODE)

    def make_anomaly(self, severity):
        return AnomalyAndForecastEvent.objects.create(
            node=self.node, anomaly_type="threshold", severity=severity,
            isolation_forest_score=0.8, forecasted_deficit_24h=9.5)

    def test_critical_anomaly_fires_one_webhook(self):
        with patch.object(n8n_webhooks, "send_event") as send, \
                self.captureOnCommitCallbacks(execute=True):
            anomaly = self.make_anomaly("CRITICAL")
        send.assert_called_once()
        event, data = send.call_args.args
        self.assertEqual(event, "critical_anomaly")
        self.assertEqual(data["anomaly_id"], anomaly.id)
        self.assertEqual(data["node_code"], NODE)
        self.assertEqual(data["governorate"], "Kasserine")
        self.assertEqual(data["severity"], "CRITICAL")

    def test_other_severities_do_not_fire(self):
        with patch.object(n8n_webhooks, "send_event") as send, \
                self.captureOnCommitCallbacks(execute=True):
            self.make_anomaly("LOW")
            self.make_anomaly("MEDIUM")
        send.assert_not_called()

    def test_updating_an_anomaly_does_not_fire_again(self):
        with patch.object(n8n_webhooks, "send_event") as send, \
                self.captureOnCommitCallbacks(execute=True):
            anomaly = self.make_anomaly("CRITICAL")
            anomaly.forecasted_deficit_24h = 20.0
            anomaly.save()
        self.assertEqual(send.call_count, 1)

    def test_anchored_receipt_fires_webhook_once_per_thread(self):
        thread = f"n8n-{uuid.uuid4()}"
        state = {"thread_id": thread, "node_code": NODE, "darja_input": "fi Kasserine urgent",
                 "moisture_pct": 28.4, "temp_c": 37.2, "flow_l_min": 182.0, "parsed_intent": {},
                 "anomaly_report": {}, "mcp_allocation": {}, "zk_receipt": {}, "skills_trace": [],
                 "final_explanation": ""}
        with patch.object(n8n_webhooks, "send_event") as send, \
                self.captureOnCommitCallbacks(execute=True):
            out = run_sovereign_agent_loop(dict(state))
        receipts = [c for c in send.call_args_list if c.args[0] == "anchored_receipt"]
        self.assertEqual(len(receipts), 1)
        data = receipts[0].args[1]
        self.assertEqual(data["tx_hash"], out["zk_receipt"]["tx_hash"])
        self.assertEqual(data["thread_id"], thread)
        self.assertEqual(data["node_code"], NODE)
        self.assertEqual(data["governorate"], "Kasserine")
        self.assertEqual(data["simulated"], out["zk_receipt"].get("simulated", False))

        with patch.object(n8n_webhooks, "send_event") as send, \
                self.captureOnCommitCallbacks(execute=True):
            run_sovereign_agent_loop(dict(state))  # meme thread : le recu est mis a jour
        self.assertEqual([c for c in send.call_args_list if c.args[0] == "anchored_receipt"], [])

    def test_failing_webhook_never_blocks_ingestion(self):
        with patch.object(n8n_webhooks, "send_event", side_effect=RuntimeError("n8n explose")), \
                self.assertLogs("tunisovereign_core.signals", level="ERROR"), \
                self.captureOnCommitCallbacks(execute=True):
            anomaly = self.make_anomaly("CRITICAL")   # ne doit pas lever
        self.assertTrue(AnomalyAndForecastEvent.objects.filter(id=anomaly.id).exists())

    def test_nothing_is_sent_by_default(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""}), \
                patch.object(n8n_webhooks, "post_json") as post, \
                self.captureOnCommitCallbacks(execute=True):
            self.make_anomaly("CRITICAL")
        post.assert_not_called()


class DarjaInboundTests(TestCase):
    """Ce que fait le workflow n8n : login du compte de service, puis POST darja-intent."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def login(self):
        response = APIClient().post("/api/auth/login/",
                                    {"username": "agent_mcp", "password": "demo1234"}, format="json")
        self.assertEqual(response.status_code, 200)
        return response.json()["access"]

    def intent_payload(self, **extra):
        payload = {"darja_input": "Ya khouya fi Kasserine el sonda habtet urgent", "node_code": NODE,
                   "moisture_pct": 28.4, "temp_c": 37.2, "flow_l_min": 182,
                   "thread_id": f"n8n-{uuid.uuid4()}"}
        payload.update(extra)
        return payload

    def test_service_account_can_forward_a_darja_message(self):
        token = self.login()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = client.post("/api/v1/darja-intent/", self.intent_payload(), format="json")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "OK")
        self.assertEqual(body["parsed_intent"]["governorate"], "Kasserine")
        self.assertTrue(body["zk_receipt"]["tx_hash"])

    def test_region_without_policy_answers_cleanly(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.login()}")
        response = client.post("/api/v1/darja-intent/",
                               self.intent_payload(darja_input="fi Tunis urgent"), format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "NO_POLICY")

    def test_message_without_text_is_rejected(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.login()}")
        response = client.post("/api/v1/darja-intent/", {"node_code": NODE}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_login_is_required(self):
        response = APIClient().post("/api/v1/darja-intent/", self.intent_payload(), format="json")
        self.assertEqual(response.status_code, 401)


class WorkflowFileTests(SimpleTestCase):
    def setUp(self):
        self.workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
        self.nodes = {node["name"]: node for node in self.workflow["nodes"]}

    def test_names_are_unique_and_connections_point_to_existing_nodes(self):
        self.assertEqual(len(self.nodes), len(self.workflow["nodes"]))
        for source, outputs in self.workflow["connections"].items():
            self.assertIn(source, self.nodes)
            for branch in outputs["main"]:
                for link in branch:
                    self.assertIn(link["node"], self.nodes)

    def test_every_node_has_the_fields_n8n_needs(self):
        for node in self.workflow["nodes"]:
            for key in ("id", "name", "type", "typeVersion", "position", "parameters"):
                self.assertIn(key, node, node.get("name"))
        ids = [node["id"] for node in self.workflow["nodes"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_two_webhooks_with_the_documented_paths(self):
        paths = {n["parameters"]["path"] for n in self.workflow["nodes"]
                 if n["type"] == "n8n-nodes-base.webhook"}
        self.assertEqual(paths, {"tunisovereign-events", "darja-in"})

    def test_alert_flow_is_routed_by_event_type(self):
        reached = set()
        stack = ["Django_Events_Webhook"]
        while stack:
            name = stack.pop()
            reached.add(name)
            for branch in self.workflow["connections"].get(name, {}).get("main", []):
                stack.extend(link["node"] for link in branch)
        self.assertIn("Notify_Operator", reached)
        self.assertIn("Notify_Auditor", reached)
        events = json.dumps([self.nodes["Is_Critical_Anomaly"], self.nodes["Is_Anchored_Receipt"]])
        self.assertIn("critical_anomaly", events)
        self.assertIn("anchored_receipt", events)

    def test_darja_flow_calls_login_then_darja_intent(self):
        chain = ["Darja_Message_Webhook", "Config", "Django_Login", "Django_Darja_Intent"]
        for source, target in zip(chain, chain[1:]):
            targets = [l["node"] for b in self.workflow["connections"][source]["main"] for l in b]
            self.assertEqual(targets, [target])
        self.assertIn("/api/auth/login/", self.nodes["Django_Login"]["parameters"]["url"])
        self.assertIn("/api/v1/darja-intent/", self.nodes["Django_Darja_Intent"]["parameters"]["url"])
        self.assertEqual(self.nodes["Darja_Message_Webhook"]["parameters"]["responseMode"], "lastNode")

    def test_no_real_secret_in_the_file(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        for marker in ("gsk_", "AGENT_PRIVATE_KEY", "0x" + "ac" * 4, "BEGIN PRIVATE KEY"):
            self.assertNotIn(marker, text)
