"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .api_rest import (
    CooperativeUnitViewSet, ResourceNodePlotViewSet, TelemetryReadingViewSet,
    AnomalyAndForecastEventViewSet, OnChainZKReceiptViewSet,
    AgentLoopExecutionViewSet,
    darja_intent_webhook,
)
from .api_stream import events_stream

router = DefaultRouter()
router.register("cooperatives", CooperativeUnitViewSet, basename="cooperatives")
router.register("resource-nodes", ResourceNodePlotViewSet, basename="resource-nodes")
router.register("telemetry", TelemetryReadingViewSet, basename="telemetry")
router.register("anomalies", AnomalyAndForecastEventViewSet, basename="anomalies")
router.register("zk-receipts", OnChainZKReceiptViewSet, basename="zk-receipts")
router.register("agent-runs", AgentLoopExecutionViewSet, basename="agent-runs")

urlpatterns = [
    path("api/v1/darja-intent/", darja_intent_webhook),
    path("api/v1/events/stream/", events_stream),
    path("api/v1/", include(router.urls)),
]
