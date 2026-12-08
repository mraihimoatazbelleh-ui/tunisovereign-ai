"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import CooperativeUnit, ResourceNodePlot, TelemetryReading


class SeedDemoTests(TestCase):
    def _add_grpc_reading(self):
        node = ResourceNodePlot.objects.get(node_code="KAS-SBEITLA-PLOT-04")
        TelemetryReading.objects.create(
            node=node, timestamp=timezone.now(), metric_type="MOISTURE",
            value=41.0, ingestion_protocol="gRPC")

    def test_if_empty_seeds_an_empty_database(self):
        call_command("seed_demo", "--if-empty", verbosity=0)
        self.assertEqual(CooperativeUnit.objects.count(), 3)
        self.assertEqual(TelemetryReading.objects.count(), 72)

    def test_if_empty_keeps_existing_readings(self):
        call_command("seed_demo", verbosity=0)
        self._add_grpc_reading()
        call_command("seed_demo", "--if-empty", verbosity=0)
        self.assertEqual(TelemetryReading.objects.filter(ingestion_protocol="gRPC").count(), 1)

    def test_without_flag_still_reseeds(self):
        call_command("seed_demo", verbosity=0)
        self._add_grpc_reading()
        call_command("seed_demo", verbosity=0)
        self.assertEqual(TelemetryReading.objects.filter(ingestion_protocol="gRPC").count(), 0)
