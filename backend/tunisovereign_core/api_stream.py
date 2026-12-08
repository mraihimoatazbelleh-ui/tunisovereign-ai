"""Flux temps reel (Server-Sent Events) : nouvelles anomalies et executions d'agent.

GET /api/v1/events/stream/  (JWT, roles auditeur, admin ou agent)

Parametres (tous optionnels) :
  since_anomaly  id d'anomalie deja vu : on n'envoie que les anomalies plus recentes
  since_run      id d'execution deja vu : idem pour les executions de l'agent
  pending        ids d'executions encore RUNNING cote client (ex. "12,15") : on les
                 renvoie une derniere fois quand elles sont terminees
  max_seconds    duree de la connexion (defaut 30, max 120) : le client se reconnecte
  interval       secondes entre deux lectures de la base (defaut 1)

Evenements : hello (ids courants), anomaly, agent_run. Les lignes ": ping" gardent la
connexion vivante.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import json
import time

from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, renderer_classes
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.utils.encoders import JSONEncoder

from .api_rest import (
    AgentLoopExecutionSerializer,
    AnomalyAndForecastEventSerializer,
    IsRegionalAuditor,
)
from .models import AgentLoopExecution, AnomalyAndForecastEvent

DEFAULT_SECONDS = 30.0
MAX_SECONDS = 120.0


class EventStreamRenderer(BaseRenderer):
    """Permet a un client (EventSource) d'envoyer Accept: text/event-stream sans erreur 406."""
    media_type = "text/event-stream"
    format = "txt"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return b"" if data is None else json.dumps(data).encode("utf-8")


def sse_message(event, data):
    return f"event: {event}\ndata: {json.dumps(data, cls=JSONEncoder)}\n\n"


def anomaly_payload(anomaly):
    data = dict(AnomalyAndForecastEventSerializer(anomaly).data)
    data["node_code"] = anomaly.node.node_code
    data["governorate"] = anomaly.node.coop.governorate
    return data


def run_payload(execution):
    data = dict(AgentLoopExecutionSerializer(execution).data)
    data["node_code"] = execution.node.node_code if execution.node_id else None
    return data


def _last_id(model):
    return model.objects.order_by("-id").values_list("id", flat=True).first() or 0


def _parse_number(raw, default, cast):
    if raw in (None, ""):
        return default
    return cast(raw)


def event_stream(since_anomaly, since_run, pending, max_seconds, interval):
    """Generateur SSE. Les executions sont envoyees a leur creation (RUNNING), puis une
    seconde fois quand elles se terminent."""
    yield "retry: 2000\n\n"
    yield sse_message("hello", {
        "last_anomaly_id": _last_id(AnomalyAndForecastEvent),
        "last_run_id": _last_id(AgentLoopExecution),
    })
    deadline = time.monotonic() + max_seconds
    pending = set(pending)
    while True:
        anomalies = (AnomalyAndForecastEvent.objects.select_related("node__coop")
                     .filter(id__gt=since_anomaly).order_by("id"))
        for anomaly in anomalies:
            since_anomaly = anomaly.id
            yield sse_message("anomaly", anomaly_payload(anomaly))

        new_runs = (AgentLoopExecution.objects.select_related("node")
                    .filter(id__gt=since_run).order_by("id"))
        for execution in new_runs:
            since_run = execution.id
            yield sse_message("agent_run", run_payload(execution))
            if not execution.final_recommendation:
                pending.add(execution.id)

        if pending:
            for execution in AgentLoopExecution.objects.select_related("node").filter(
                    id__in=pending).order_by("id"):
                if execution.final_recommendation:
                    pending.discard(execution.id)
                    yield sse_message("agent_run", run_payload(execution))

        if time.monotonic() >= deadline:
            return
        yield ": ping\n\n"
        time.sleep(interval)


@api_view(["GET"])
@permission_classes([IsRegionalAuditor])
@renderer_classes([JSONRenderer, EventStreamRenderer])
def events_stream(request):
    params = request.query_params
    try:
        since_anomaly = _parse_number(params.get("since_anomaly"), None, int)
        since_run = _parse_number(params.get("since_run"), None, int)
        max_seconds = _parse_number(params.get("max_seconds"), DEFAULT_SECONDS, float)
        interval = _parse_number(params.get("interval"), 1.0, float)
        pending = [int(x) for x in params.get("pending", "").split(",") if x.strip()]
    except ValueError:
        return Response({"detail": "Parametres invalides (entiers ou nombres attendus)."},
                        status=status.HTTP_400_BAD_REQUEST)

    # Sans since_*, on ne renvoie que ce qui arrive APRES la connexion.
    if since_anomaly is None:
        since_anomaly = _last_id(AnomalyAndForecastEvent)
    if since_run is None:
        since_run = _last_id(AgentLoopExecution)
    max_seconds = min(max(max_seconds, 0.05), MAX_SECONDS)
    interval = min(max(interval, 0.02), 10.0)

    response = StreamingHttpResponse(
        event_stream(since_anomaly, since_run, pending, max_seconds, interval),
        content_type="text/event-stream",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"  # evite la mise en tampon par nginx
    return response
