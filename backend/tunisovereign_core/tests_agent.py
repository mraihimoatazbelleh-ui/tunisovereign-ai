"""Tests de l'agent LangGraph : chaque chemin du graphe + persistance.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from unittest import skipUnless

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.langgraph_agent import (  # noqa: E402
    resume_thread,
    route_after_allocation,
    route_after_validation,
    run_sovereign_agent_loop,
)
from tunisovereign_core.models import AgentLoopExecution, OnChainZKReceipt  # noqa: E402

NODE = "KAS-SBEITLA-PLOT-04"


def make_state(text, moisture=28.4, temp=37.2, flow=182.0):
    """Etat initial d'une demande (un thread_id neuf a chaque appel)."""
    return {
        "thread_id": f"test-{uuid.uuid4()}",
        "node_code": NODE,
        "darja_input": text,
        "moisture_pct": moisture,
        "temp_c": temp,
        "flow_l_min": flow,
        "parsed_intent": {},
        "anomaly_report": {},
        "mcp_allocation": {},
        "zk_receipt": {},
        "skills_trace": [],
        "final_explanation": "",
    }


class AgentTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)  # Kasserine, Sidi Bouzid, Gafsa + le noeud KAS


class RoutingTests(TestCase):
    """Les aretes conditionnelles du graphe, sans base de donnees."""

    def test_after_allocation(self):
        self.assertEqual(route_after_allocation({"status": "NO_POLICY"}), "explain")
        self.assertEqual(route_after_allocation({"status": "OK"}), "validate_policy")

    def test_after_validation(self):
        within = {"within_quota": True}
        over = {"within_quota": False}
        self.assertEqual(route_after_validation(
            {"mcp_allocation": within, "correction_iterations": 0}), "settle")
        self.assertEqual(route_after_validation(
            {"mcp_allocation": over, "correction_iterations": 0}), "correct_quota")
        self.assertEqual(route_after_validation(
            {"mcp_allocation": over, "correction_iterations": 2}), "correct_quota")
        self.assertEqual(route_after_validation(
            {"mcp_allocation": over, "correction_iterations": 3}), "settle")


class AgentPathTests(AgentTestCase):
    def test_normal_case_matches_previous_behavior(self):
        out = run_sovereign_agent_loop(make_state("Ya khouya fi Kasserine el sonda habtet urgent"),
                                    persist=False)
        self.assertEqual(out["status"], "OK")
        self.assertEqual(out["correction_iterations"], 0)
        self.assertTrue(any(item.startswith("LLM::") for item in out["skills_trace"]))
        self.assertTrue(out["mcp_allocation"]["within_quota"])
        self.assertTrue(out["zk_receipt"]["tx_hash"])
        self.assertIn("Anchored ZK Commitment", out["final_explanation"])

    def test_quota_overage_is_corrected(self):
        out = run_sovereign_agent_loop(make_state("fi Gafsa urgent"), persist=False)
        quota = out["mcp_allocation"]["max_daily_quota"]
        self.assertEqual(out["status"], "CORRECTED")
        self.assertTrue(1 <= out["correction_iterations"] <= 3)
        self.assertTrue(out["mcp_allocation"]["within_quota"])
        self.assertLessEqual(out["mcp_allocation"]["recommended_units"], quota)
        self.assertLessEqual(out["zk_receipt"]["public_inputs"]["approved_units"], quota)
        self.assertTrue(any(t.startswith("PolicyCorrection#1") for t in out["skills_trace"]))

    def test_correction_loop_is_bounded_and_clamped(self):
        calls = []

        def stubborn(governorate, current_metric_value, ambient_temp_c, requested_units):
            calls.append(requested_units)  # un MCP qui ne corrige jamais
            return {"governorate": governorate, "priority_tier": "x",
                    "requested_units": requested_units, "recommended_units": 5000.0,
                    "max_daily_quota": 4200.0, "within_quota": False,
                    "overage_units": 800.0, "utilization_ratio": 1.19}

        with patch("agent.langgraph_agent.calculate_sovereign_quota_allocation", stubborn):
            out = run_sovereign_agent_loop(make_state("fi Kasserine urgent"), persist=False)
        self.assertEqual(out["correction_iterations"], 3)  # 3 corrections au plus
        self.assertEqual(len(calls), 1 + 3)  # 1 appel initial + 3 corrections
        self.assertEqual(out["status"], "CORRECTED")
        self.assertEqual(out["zk_receipt"]["public_inputs"]["approved_units"], 4200.0)  # plafonne au quota
        self.assertTrue(any(t.startswith("PolicyClamp") for t in out["skills_trace"]))

    def test_unknown_governorate_gives_no_policy(self):
        out = run_sovereign_agent_loop(make_state("fi Tunis urgent"), persist=False)
        self.assertEqual(out["status"], "NO_POLICY")
        self.assertEqual(out["zk_receipt"], {})  # aucun reglement
        self.assertTrue(any(item.startswith("LLM::") for item in out["skills_trace"]))
        self.assertIn("No quota policy", out["final_explanation"])
        self.assertIn("Tunis", out["final_explanation"])

    def test_invalid_measurement_is_not_hidden_as_no_policy(self):
        with self.assertRaises(ValueError):
            run_sovereign_agent_loop(make_state("fi Kasserine urgent", moisture=150.0),
                                    persist=False)

    def test_critical_anomaly_is_reported(self):
        out = run_sovereign_agent_loop(make_state("fi Kasserine urgent", moisture=10.0, flow=12.0),
                                    persist=False)
        self.assertTrue(out["anomaly_report"]["is_anomaly"])
        self.assertEqual(out["anomaly_report"]["severity"], "CRITICAL")
        self.assertIn("CRITICAL", out["final_explanation"])


class AgentPersistenceTests(AgentTestCase):
    def test_execution_and_receipt_are_recorded(self):
        state = make_state("fi Kasserine urgent")
        out = run_sovereign_agent_loop(state, trigger_source="ANOMALY_ALERT")
        execution = AgentLoopExecution.objects.get(thread_id=state["thread_id"])
        self.assertEqual(execution.node.node_code, NODE)
        self.assertEqual(execution.trigger_source, "ANOMALY_ALERT")
        self.assertEqual(execution.skills_executed, out["skills_trace"])
        self.assertEqual(execution.final_recommendation, out["final_explanation"])
        self.assertEqual(execution.parsed_intent_json["governorate"], "Kasserine")
        receipt = execution.zk_receipt
        self.assertEqual(receipt.tx_hash, out["zk_receipt"]["tx_hash"])
        self.assertEqual(receipt.is_verified_on_chain,
                        not out["zk_receipt"].get("simulated", False))

    def test_corrected_run_records_every_mcp_call(self):
        state = make_state("fi Gafsa urgent")
        out = run_sovereign_agent_loop(state)
        execution = AgentLoopExecution.objects.get(thread_id=state["thread_id"])
        self.assertEqual(len(execution.mcp_tools_invoked), 1 + out["correction_iterations"])

    def test_no_policy_execution_has_no_receipt(self):
        state = make_state("fi Tunis urgent")
        run_sovereign_agent_loop(state)
        execution = AgentLoopExecution.objects.get(thread_id=state["thread_id"])
        self.assertIn("No quota policy", execution.final_recommendation)
        self.assertFalse(OnChainZKReceipt.objects.filter(agent_execution=execution).exists())

    def test_persist_false_writes_nothing(self):
        before = AgentLoopExecution.objects.count()
        run_sovereign_agent_loop(make_state("fi Kasserine urgent"), persist=False)
        self.assertEqual(AgentLoopExecution.objects.count(), before)

    def test_rerun_of_same_thread_updates_one_row(self):
        state = make_state("fi Kasserine urgent")
        run_sovereign_agent_loop(state)
        run_sovereign_agent_loop(state)
        self.assertEqual(AgentLoopExecution.objects.filter(thread_id=state["thread_id"]).count(), 1)

    @skipUnless(connection.vendor == "postgresql", "point de reprise : PostgreSQL requis")
    def test_resumed_thread_returns_same_state(self):
        state = make_state("fi Gafsa urgent")
        out = run_sovereign_agent_loop(state)
        resumed = resume_thread(state["thread_id"])  # nouvelle connexion, comme apres un redemarrage
        self.assertEqual(resumed, dict(out))
        self.assertEqual(resumed["status"], "CORRECTED")

    def test_unknown_thread_cannot_be_resumed(self):
        self.assertIsNone(resume_thread(f"unknown-{uuid.uuid4()}"))