"""Serveur MCP TuniSovereign (FastMCP, transport stdio).

Lancement : python mcp_server/tunisovereign_mcp.py
Les politiques de quota sont lues dans la base (CooperativeUnit) et le seuil
d'humidite vient de ml/constants.py : plus aucune valeur codee en dur ici.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import math
import os
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
# FastMCP appelle les tools synchrones dans sa boucle asyncio : sans ceci,
# Django refuse les requetes ORM (SynchronousOnlyOperation).
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

import django  # noqa: E402

django.setup()

from mcp.server.fastmcp import FastMCP  # noqa: E402
from tunisovereign_core.ml.constants import MOISTURE_THRESHOLD_PCT  # noqa: E402
from tunisovereign_core.models import (  # noqa: E402
    AnomalyAndForecastEvent,
    CooperativeUnit,
    TelemetryReading,
)

mcp = FastMCP("TuniSovereign-MCP-Server")

MAX_ANOMALIES_LIMIT = 50


def _check_number(name, value, low, high):
    """Valide qu'une entree est un nombre fini compris entre low et high."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")


@mcp.resource("tunisovereign://governorate/{governorate}/quota-policy")
def get_governorate_quota_policy(governorate: str) -> dict:
    '''Politique de quota d'un gouvernorat, lue depuis CooperativeUnit.
    Le nom doit etre identique a celui de la base (ex. "Sidi Bouzid").'''
    governorate = unquote(governorate)
    coops = list(CooperativeUnit.objects.filter(governorate=governorate))
    if not coops:
        known = sorted(set(CooperativeUnit.objects.values_list("governorate", flat=True)))
        raise ValueError(f"Unknown governorate: {governorate!r}. Known: {known}")
    return {
        "governorate": governorate,
        "max_daily_quota": float(sum(c.daily_quota_limit for c in coops)),
        "critical_threshold": MOISTURE_THRESHOLD_PCT,
        "priority_tier": coops[0].track_domain,
        "cooperatives": [c.name for c in coops],
    }


@mcp.resource("tunisovereign://governorate/{governorate}/recent-telemetry")
def get_recent_telemetry(governorate: str) -> dict:
    """Derniers releves de telemetrie d'un gouvernorat, du plus recent au plus ancien."""
    governorate = unquote(governorate)

    limit = 5

    if not CooperativeUnit.objects.filter(governorate=governorate).exists():
        known = sorted(set(
            CooperativeUnit.objects.values_list("governorate", flat=True)
        ))
        raise ValueError(
            f"Unknown governorate: {governorate!r}. Known: {known}"
        )

    readings = (
        TelemetryReading.objects
        .select_related("node", "node__coop")
        .filter(node__coop__governorate=governorate)
        .order_by("-timestamp")[:limit]
    )

    items = [{
        "node_code": reading.node.node_code,
        "timestamp": reading.timestamp.isoformat(),
        "metric_type": reading.metric_type,
        "value": reading.value,
        "ingestion_protocol": reading.ingestion_protocol,
    } for reading in readings]

    return {
        "governorate": governorate,
        "count": len(items),
        "readings": items,
    }


@mcp.tool()
def calculate_sovereign_quota_allocation(
    governorate: str,
    current_metric_value: float,
    ambient_temp_c: float = 31.0,
    requested_units: float = 1200.0,
) -> dict:
    '''Propose une allocation. La proposition peut depasser le quota du
    gouvernorat (within_quota=False) : c'est a l'agent de la corriger.'''
    _check_number("current_metric_value", current_metric_value, 0.0, 100.0)
    _check_number("ambient_temp_c", ambient_temp_c, -20.0, 60.0)
    _check_number("requested_units", requested_units, 0.0, 1_000_000.0)

    policy = get_governorate_quota_policy(governorate)
    max_quota = policy["max_daily_quota"]
    threshold = policy["critical_threshold"]

    stress_factor = (1.0
                     + max(0.0, (threshold - current_metric_value) / 100.0)
                     + max(0.0, (ambient_temp_c - 28.0) / 100.0))
    recommended = round(requested_units * stress_factor, 2)

    return {
        "governorate": governorate,
        "priority_tier": policy["priority_tier"],
        "requested_units": requested_units,
        "recommended_units": recommended,
        "max_daily_quota": max_quota,
        "within_quota": recommended <= max_quota,
        "overage_units": round(max(0.0, recommended - max_quota), 2),
        "utilization_ratio": round(recommended / max(1.0, max_quota), 4),
    }


@mcp.tool()
def get_recent_anomalies(governorate: str = "", limit: int = 5) -> dict:
    '''Dernieres anomalies detectees par le moteur ML (les plus recentes
    d'abord), filtrables par gouvernorat. limit : 1 a 50.'''
    _check_number("limit", limit, 1, float("inf"))
    limit = min(int(limit), MAX_ANOMALIES_LIMIT)
    events = AnomalyAndForecastEvent.objects.select_related("node__coop")
    if governorate:
        events = events.filter(node__coop__governorate=governorate)
    events = events.order_by("-detected_at")[:limit]
    items = [{
        "node_code": e.node.node_code,
        "governorate": e.node.coop.governorate,
        "detected_at": e.detected_at.isoformat(),
        "anomaly_type": e.anomaly_type,
        "severity": e.severity,
        "isolation_forest_score": e.isolation_forest_score,
        "forecasted_deficit_24h": e.forecasted_deficit_24h,
    } for e in events]
    return {"count": len(items), "anomalies": items}


@mcp.prompt()
def sovereign_auditor_system_prompt(track_name: str, governorate: str) -> str:
    '''Standardized system prompt template for the TuniSovereign LangGraph agent.'''
    return (
        f"You are the autonomous TuniSovereign-AI auditor for {track_name} in {governorate}, Tunisia. "
        "Always verify telemetry anomalies via ML, check governorate quotas via MCP tools, and anchor "
        "privacy-preserving ZK commitments before authorizing physical actuation or fund release."
    )


if __name__ == "__main__":
    mcp.run()