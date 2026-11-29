import sys
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.tunisovereign_mcp import (  # noqa: E402
    calculate_sovereign_quota_allocation as allocate,
    get_governorate_quota_policy as policy,
    get_recent_anomalies,
)
from tunisovereign_core.ml.constants import MOISTURE_THRESHOLD_PCT  # noqa: E402
from tunisovereign_core.models import (  # noqa: E402
    AnomalyAndForecastEvent,
    CooperativeUnit,
    ResourceNodePlot,
)


class McpDbTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        CooperativeUnit.objects.create(
            name="Test Coop Kasserine", governorate="Kasserine", daily_quota_limit=4200.0)
        CooperativeUnit.objects.create(
            name="Test Coop Sidi Bouzid", governorate="Sidi Bouzid", daily_quota_limit=3600.0)
        CooperativeUnit.objects.create(
            name="Test Coop Gafsa A", governorate="Gafsa", daily_quota_limit=1000.0)
        CooperativeUnit.objects.create(
            name="Test Coop Gafsa B", governorate="Gafsa", daily_quota_limit=2000.0)


class PolicyTests(McpDbTestCase):
    def test_quota_and_threshold_come_from_db_and_constants(self):
        result = policy("Kasserine")
        self.assertEqual(result["max_daily_quota"], 4200.0)
        self.assertEqual(result["critical_threshold"], MOISTURE_THRESHOLD_PCT)

    def test_quotas_are_summed_over_cooperatives(self):
        self.assertEqual(policy("Gafsa")["max_daily_quota"], 3000.0)

    def test_unknown_governorate_raises(self):
        with self.assertRaises(ValueError):
            policy("Tunis")

    def test_name_with_space_and_url_encoded_name(self):
        self.assertEqual(policy("Sidi Bouzid")["max_daily_quota"], 3600.0)
        self.assertEqual(policy("Sidi%20Bouzid")["max_daily_quota"], 3600.0)

    def test_name_must_match_database_spelling(self):
        with self.assertRaises(ValueError):
            policy("Sidi_Bouzid")


class AllocationTests(McpDbTestCase):
    def test_stressed_node_within_quota(self):
        result = allocate("Kasserine", 28.4)
        self.assertAlmostEqual(result["recommended_units"], 1315.2)
        self.assertTrue(result["within_quota"])
        self.assertEqual(result["overage_units"], 0.0)

    def test_request_above_quota_is_proposed_not_capped(self):
        result = allocate("Sidi Bouzid", 28.4, requested_units=5000)
        self.assertFalse(result["within_quota"])
        self.assertGreater(result["recommended_units"], result["max_daily_quota"])
        self.assertAlmostEqual(result["overage_units"], 1880.0)

    def test_no_stress_keeps_requested_units(self):
        result = allocate("Kasserine", 60.0, ambient_temp_c=20.0, requested_units=1000)
        self.assertEqual(result["recommended_units"], 1000.0)
        self.assertTrue(result["within_quota"])

    def test_exactly_at_quota_is_within(self):
        result = allocate("Kasserine", 60.0, ambient_temp_c=20.0, requested_units=4200)
        self.assertTrue(result["within_quota"])
        self.assertEqual(result["utilization_ratio"], 1.0)


class ValidationTests(McpDbTestCase):
    def test_negative_requested_units_rejected(self):
        with self.assertRaises(ValueError):
            allocate("Kasserine", 28.4, requested_units=-5)

    def test_moisture_above_100_rejected(self):
        with self.assertRaises(ValueError):
            allocate("Kasserine", 140.0)

    def test_negative_moisture_rejected(self):
        with self.assertRaises(ValueError):
            allocate("Kasserine", -3.0)

    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            allocate("Kasserine", float("nan"))

    def test_temperature_out_of_range_rejected(self):
        with self.assertRaises(ValueError):
            allocate("Kasserine", 28.4, ambient_temp_c=200.0)


class AnomalyToolTests(McpDbTestCase):
    def _create_event(self):
        coop = CooperativeUnit.objects.get(governorate="Kasserine")
        owner = get_user_model().objects.create(username="mcp_test_owner")
        node = ResourceNodePlot.objects.create(
            coop=coop, owner=owner, node_code="TEST-NODE-1",
            crop_or_sector_type="Olive")
        return AnomalyAndForecastEvent.objects.create(
            node=node, anomaly_type="zscore+threshold", severity="CRITICAL",
            isolation_forest_score=0.7, forecasted_deficit_24h=5.0)

    def test_empty_when_no_event(self):
        self.assertEqual(get_recent_anomalies(), {"count": 0, "anomalies": []})

    def test_returns_event_fields(self):
        self._create_event()
        result = get_recent_anomalies()
        self.assertEqual(result["count"], 1)
        item = result["anomalies"][0]
        self.assertEqual(item["node_code"], "TEST-NODE-1")
        self.assertEqual(item["governorate"], "Kasserine")
        self.assertEqual(item["severity"], "CRITICAL")

    def test_filter_by_governorate(self):
        self._create_event()
        self.assertEqual(get_recent_anomalies("Kasserine")["count"], 1)
        self.assertEqual(get_recent_anomalies("Gafsa")["count"], 0)

    def test_invalid_limit_rejected(self):
        with self.assertRaises(ValueError):
            get_recent_anomalies(limit=0)

    def test_huge_limit_is_capped_not_rejected(self):
        self._create_event()
        self.assertEqual(get_recent_anomalies(limit=1000)["count"], 1)