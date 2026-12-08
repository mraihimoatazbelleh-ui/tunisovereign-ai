"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.utils import timezone
from rest_framework.test import APITestCase
from unittest.mock import patch
import builtins
from .models import (
    StakeholderUser, CooperativeUnit, ResourceNodePlot, TelemetryReading,
)


class RestApiTests(APITestCase):
    def setUp(self):
        self.member = StakeholderUser.objects.create_user(
            username="member", password="x", role="COOP_MEMBER")
        self.auditor = StakeholderUser.objects.create_user(
            username="auditor", password="x", role="REGIONAL_AUDITOR")
        self.admin = StakeholderUser.objects.create_user(
            username="admin", password="x", role="NATIONAL_ADMIN")
        self.coop = CooperativeUnit.objects.create(
            name="Coop Test", governorate="Kasserine", daily_quota_limit=4000)
        self.node = ResourceNodePlot.objects.create(
            coop=self.coop, owner=self.member, node_code="TST-01",
            crop_or_sector_type="olive")
        TelemetryReading.objects.create(
            node=self.node, timestamp=timezone.now(),
            metric_type="MOISTURE", value=40.0)
        TelemetryReading.objects.create(
            node=self.node, timestamp=timezone.now(),
            metric_type="TEMP", value=30.0)

    def test_unauthenticated_is_rejected(self):
        r = self.client.get("/api/v1/cooperatives/")
        self.assertIn(r.status_code, (401, 403))

    def test_member_cannot_read_anomalies(self):
        self.client.force_authenticate(self.member)
        r = self.client.get("/api/v1/anomalies/")
        self.assertEqual(r.status_code, 403)

    def test_auditor_can_read_anomalies(self):
        self.client.force_authenticate(self.auditor)
        r = self.client.get("/api/v1/anomalies/")
        self.assertEqual(r.status_code, 200)

    def test_list_cooperatives(self):
        self.client.force_authenticate(self.member)
        r = self.client.get("/api/v1/cooperatives/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 1)

    def test_create_cooperative_201(self):
        # Only a national admin may create a cooperative.
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/v1/cooperatives/", {
            "name": "Nouvelle", "governorate": "Gafsa",
            "daily_quota_limit": 4200}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_negative_quota_400(self):
        # Permission is checked before validation, so use an admin.
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/v1/cooperatives/", {
            "name": "Bad", "governorate": "Gafsa",
            "daily_quota_limit": -5}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("daily_quota_limit", r.json())

    def test_unknown_cooperative_404(self):
        self.client.force_authenticate(self.member)
        r = self.client.get(
            "/api/v1/cooperatives/00000000-0000-0000-0000-000000000000/")
        self.assertEqual(r.status_code, 404)

    def test_filter_by_governorate(self):
        CooperativeUnit.objects.create(
            name="Autre", governorate="Gafsa", daily_quota_limit=3000)
        self.client.force_authenticate(self.member)
        r = self.client.get("/api/v1/cooperatives/?governorate=Kasserine")
        self.assertEqual(r.json()["count"], 1)

    def test_telemetry_filter_by_metric(self):
        self.client.force_authenticate(self.member)
        r = self.client.get("/api/v1/telemetry/?metric_type=MOISTURE")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 1)

    def test_moisture_out_of_range_400(self):
        # Telemetry writes need an auditor, admin or agent service.
        self.client.force_authenticate(self.auditor)
        r = self.client.post("/api/v1/telemetry/", {
            "node": self.node.id, "timestamp": "2026-11-18T10:00:00Z",
            "metric_type": "MOISTURE", "value": 150}, format="json")
        self.assertEqual(r.status_code, 400)

    # --- webhook /api/v1/darja-intent/ (JWT requis) --------------------------
    def test_darja_requires_authentication(self):
        r = self.client.post("/api/v1/darja-intent/", {"text": "x"}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_darja_empty_400(self):
        self.client.force_authenticate(self.member)
        r = self.client.post("/api/v1/darja-intent/", {}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_darja_non_numeric_sensor_value_400(self):
        self.client.force_authenticate(self.member)
        r = self.client.post(
            "/api/v1/darja-intent/",
            {"text": "nheb nsqi", "moisture_pct": "abc"}, format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_darja_agent_unavailable_503(self):
        self.client.force_authenticate(self.member)
        original_import = builtins.__import__

        def mocked_import(name, *args, **kwargs):
            if name == "agent.langgraph_agent":
                raise ImportError("Agent indisponible")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=mocked_import):
            r = self.client.post(
                "/api/v1/darja-intent/",
                {"text": "nheb nsqi"},
                format="json",
            )
        self.assertEqual(r.status_code, 503)

# --- Agent runs API ---------------------------------------------------------
class AgentRunApiTests(APITestCase):
    def setUp(self):
        from .models import AgentLoopExecution

        self.AgentLoopExecution = AgentLoopExecution

        self.member = StakeholderUser.objects.create_user(
            username="agent_member", password="x", role="COOP_MEMBER"
        )
        self.auditor = StakeholderUser.objects.create_user(
            username="agent_auditor", password="x", role="REGIONAL_AUDITOR"
        )
        self.admin = StakeholderUser.objects.create_user(
            username="agent_admin", password="x", role="NATIONAL_ADMIN"
        )
        self.agent_service = StakeholderUser.objects.create_user(
            username="agent_service", password="x", role="AGENT_SERVICE"
        )

        self.coop = CooperativeUnit.objects.create(
            name="Agent Test Coop",
            governorate="Kasserine",
            daily_quota_limit=4000,
        )
        self.node = ResourceNodePlot.objects.create(
            coop=self.coop,
            owner=self.member,
            node_code="AGENT-TST-01",
            crop_or_sector_type="olive",
        )

        self.payload = {
            "node_code": "AGENT-TST-01",
            "darja_input": "nheb nsqi el zitoun",
            "moisture_pct": 28.4,
            "temp_c": 37.2,
            "flow_l_min": 182.0,
        }

    def fake_agent_run(self, state, trigger_source="DARJA_REQUEST", persist=True):
        execution = self.AgentLoopExecution.objects.create(
            thread_id=state["thread_id"],
            node=self.node,
            trigger_source=trigger_source,
            darja_transcript=state["darja_input"],
            final_recommendation="Test recommendation",
            confidence_score=0.95,
        )
        return {
            "status": "OK",
            "final_explanation": "Test explanation",
        }

    def test_auditor_can_create_agent_run(self):
        from unittest.mock import patch

        self.client.force_authenticate(self.auditor)

        with patch(
            "agent.langgraph_agent.run_sovereign_agent_loop",
            side_effect=self.fake_agent_run,
        ):
            response = self.client.post(
                "/api/v1/agent-runs/",
                self.payload,
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["agent_status"], "OK")
        self.assertEqual(
            response.data["final_explanation"],
            "Test explanation",
        )
        self.assertTrue(
            self.AgentLoopExecution.objects.filter(
                node=self.node,
                trigger_source="MANUAL",
            ).exists()
        )

    def test_member_cannot_create_agent_run(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(
            "/api/v1/agent-runs/",
            self.payload,
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_agent_service_can_create_agent_run(self):
        from unittest.mock import patch

        self.client.force_authenticate(self.agent_service)

        with patch(
            "agent.langgraph_agent.run_sovereign_agent_loop",
            side_effect=self.fake_agent_run,
        ):
            response = self.client.post(
                "/api/v1/agent-runs/",
                self.payload,
                format="json",
            )

        self.assertEqual(response.status_code, 201)

    def test_unknown_node_returns_404(self):
        self.client.force_authenticate(self.auditor)
        payload = dict(self.payload)
        payload["node_code"] = "UNKNOWN-NODE"

        response = self.client.post(
            "/api/v1/agent-runs/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    def test_invalid_moisture_returns_400(self):
        self.client.force_authenticate(self.auditor)
        payload = dict(self.payload)
        payload["moisture_pct"] = 150

        response = self.client.post(
            "/api/v1/agent-runs/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_auditor_can_retrieve_agent_run(self):
        execution = self.AgentLoopExecution.objects.create(
            thread_id="retrieve-test-001",
            node=self.node,
            trigger_source="MANUAL",
            darja_transcript="Test transcript",
        )

        self.client.force_authenticate(self.auditor)
        response = self.client.get(
            f"/api/v1/agent-runs/{execution.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["thread_id"],
            "retrieve-test-001",
        )

    def test_member_cannot_retrieve_agent_run(self):
        execution = self.AgentLoopExecution.objects.create(
            thread_id="forbidden-test-001",
            node=self.node,
            trigger_source="MANUAL",
            darja_transcript="Test transcript",
        )

        self.client.force_authenticate(self.member)
        response = self.client.get(
            f"/api/v1/agent-runs/{execution.id}/"
        )

        self.assertEqual(response.status_code, 403)

    def test_agent_run_requires_authentication(self):
        response = self.client.post(
            "/api/v1/agent-runs/",
            self.payload,
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))
