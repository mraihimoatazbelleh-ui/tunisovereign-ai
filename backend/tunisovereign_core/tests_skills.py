"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.test import SimpleTestCase

from agent.skills.tunisovereign_skills import (
    DarjaDialectParserSkill,
    QuotaExceededError,
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)
from tunisovereign_core.ml.engine import evaluate

# Mesure normale pour le modele de reference (debit proche de 12 L/min)
NORMAL = (45.0, 25.0, 12.0)


class DarjaSkillTests(SimpleTestCase):
    def setUp(self):
        self.skill = DarjaDialectParserSkill()

    def test_canonical_name_with_space(self):
        result = self.skill.execute("Ya khouya fi Sidi Bouzid el miyeh")
        self.assertEqual(result["governorate"], "Sidi Bouzid")

    def test_underscore_and_accents_are_normalized(self):
        self.assertEqual(self.skill.execute("fi Sidi_Bouzid")["governorate"],
                         "Sidi Bouzid")
        self.assertEqual(self.skill.execute("fi Béja")["governorate"], "Beja")

    def test_arabic_script_and_urgent_word(self):
        result = self.skill.execute("سلام من القصرين عاجل")
        self.assertEqual(result["governorate"], "Kasserine")
        self.assertEqual(result["intent_type"], "URGENT_QUOTA_AND_ANOMALY_CHECK")

    def test_arabizi_urgent_vs_routine(self):
        urgent = self.skill.execute("fi Gafsa el sonda habtet, nheb urgent")
        routine = self.skill.execute("nheb na3ref el wad3 fi Gafsa")
        self.assertEqual(urgent["intent_type"], "URGENT_QUOTA_AND_ANOMALY_CHECK")
        self.assertEqual(urgent["requested_units"], 3200.0)
        self.assertEqual(routine["intent_type"], "ROUTINE_STATUS_QUERY")
        self.assertEqual(routine["requested_units"], 1800.0)

    def test_unknown_place_uses_default_and_no_false_match(self):
        # "Tunisie" ne doit pas etre pris pour "Tunis"
        self.assertEqual(self.skill.execute("fi Tunisie")["governorate"], "Kasserine")
        self.assertEqual(self.skill.execute("bonjour", default_gov="Gafsa")["governorate"],
                         "Gafsa")


class TelemetryAnomalySkillTests(SimpleTestCase):
    def setUp(self):
        self.skill = TelemetryAnomalySkill()

    def test_normal_measurement(self):
        result = self.skill.execute(*NORMAL)
        self.assertFalse(result["is_anomaly"])
        self.assertEqual(result["severity"], "LOW")
        self.assertEqual(result["diagnosis"], "Normal operating envelope")

    def test_low_moisture_is_anomaly(self):
        result = self.skill.execute(28.0, 25.0, 12.0)
        self.assertTrue(result["is_anomaly"])
        self.assertIn("threshold", result["method"])

    def test_very_low_moisture_is_critical(self):
        result = self.skill.execute(10.0, 25.0, 12.0)
        self.assertTrue(result["is_anomaly"])
        self.assertEqual(result["severity"], "CRITICAL")

    def test_threshold_boundary(self):
        # 35.0 n'est pas sous le seuil, 34.9 l'est
        self.assertNotIn("threshold", self.skill.execute(35.0, 25.0, 12.0)["method"])
        self.assertIn("threshold", self.skill.execute(34.9, 25.0, 12.0)["method"])

    def test_output_format_and_delegation_to_engine(self):
        result = self.skill.execute(*NORMAL)
        for key in ("skill", "is_anomaly", "severity", "anomaly_confidence",
                    "diagnosis"):
            self.assertIn(key, result)
        self.assertEqual(result["skill"], "TelemetryAnomalySkill")
        self.assertEqual(result["anomaly_confidence"], evaluate(*NORMAL)["score"])


class ZKSkillTests(SimpleTestCase):
    ARGS = dict(node_code="KAS-SBEITLA-PLOT-04", governorate="Kasserine",
                approved_units=100.0, max_quota=200.0, thread_id="t1")

    def setUp(self):
        self.skill = ZKContractSettlementSkill()

    def test_hash_is_deterministic(self):
        first = self.skill.execute(**self.ARGS)
        second = self.skill.execute(**self.ARGS)
        self.assertEqual(first["zk_commitment_hash"], second["zk_commitment_hash"])
        self.assertEqual(first["tx_hash"], second["tx_hash"])
        self.assertTrue(first["zk_commitment_hash"].startswith("0x"))

    def test_different_units_give_different_hash(self):
        other = dict(self.ARGS, approved_units=150.0)
        self.assertNotEqual(self.skill.execute(**self.ARGS)["zk_commitment_hash"],
                            self.skill.execute(**other)["zk_commitment_hash"])

    def test_exact_quota_is_accepted(self):
        result = self.skill.execute(**dict(self.ARGS, approved_units=200.0))
        self.assertTrue(result["public_inputs"]["quota_compliance_verified"])

    def test_over_quota_raises_controlled_error(self):
        with self.assertRaises(QuotaExceededError):
            self.skill.execute(**dict(self.ARGS, approved_units=300.0))
        self.assertTrue(issubclass(QuotaExceededError, ValueError))

    def test_public_inputs_are_returned(self):
        public = self.skill.execute(**self.ARGS)["public_inputs"]
        self.assertEqual(public["governorate"], "Kasserine")
        self.assertEqual(public["approved_units"], 100.0)
        self.assertEqual(public["max_quota"], 200.0)