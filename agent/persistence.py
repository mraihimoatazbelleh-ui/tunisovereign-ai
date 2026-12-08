"""Persistance de l'agent.

- checkpointer() : point de reprise PostgreSQL (une ligne par etape et par thread_id).
  Sans PostgreSQL (SQLite) ou sans le paquet, on renvoie None et l'agent tourne sans reprise.
- open_execution() / close_execution() : journal dans AgentLoopExecution (et le recu
  dans OnChainZKReceipt), lisible ensuite en REST et en GraphQL.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import logging
from contextlib import contextmanager

from django.db import connection

logger = logging.getLogger(__name__)

MCP_TOOL = "calculate_sovereign_quota_allocation"


# ------------------------------------------------------------ point de reprise

def _conninfo():
    """Chaine de connexion libpq de la base Django courante (la base de test pendant les tests)."""
    cfg = connection.settings_dict
    if "postgresql" not in cfg["ENGINE"]:
        return None
    from psycopg.conninfo import make_conninfo
    return make_conninfo(
        host=cfg.get("HOST") or "localhost",
        port=cfg.get("PORT") or "5432",
        dbname=cfg["NAME"],
        user=cfg.get("USER"),
        password=cfg.get("PASSWORD"),
    )


@contextmanager
def checkpointer():
    """Donne un PostgresSaver pret a l'emploi, ou None s'il n'est pas disponible."""
    try:
        conninfo = _conninfo()
        from langgraph.checkpoint.postgres import PostgresSaver
    except ImportError:
        logger.warning("langgraph-checkpoint-postgres / psycopg absents : agent sans reprise.")
        yield None
        return
    if conninfo is None:
        yield None
        return
    with PostgresSaver.from_conn_string(conninfo) as saver:
        saver.setup()  # cree les tables du point de reprise si besoin
        yield saver


# ------------------------------------------------------------ journal des executions

def open_execution(state, trigger_source):
    """Cree (ou rouvre) la ligne d'execution AVANT la boucle : si l'agent plante,
    la trace de la tentative reste visible pour l'auditeur."""
    from tunisovereign_core.models import AgentLoopExecution, ResourceNodePlot

    node = ResourceNodePlot.objects.filter(node_code=state["node_code"]).first()
    execution = (AgentLoopExecution.objects
                 .filter(thread_id=state["thread_id"]).order_by("-id").first())
    if execution is None:
        execution = AgentLoopExecution(thread_id=state["thread_id"])
    execution.node = node
    execution.trigger_source = trigger_source
    execution.darja_transcript = state["darja_input"]
    execution.parsed_intent_json = {}
    execution.mcp_tools_invoked = []
    execution.skills_executed = []
    execution.final_recommendation = ""
    execution.confidence_score = 0.0
    execution.save()
    return execution


def close_execution(execution, final):
    """Complete la ligne avec le resultat de la boucle, et enregistre le recu ZK."""
    from tunisovereign_core.models import OnChainZKReceipt

    trace = final["skills_trace"]
    execution.parsed_intent_json = final["parsed_intent"]
    execution.mcp_tools_invoked = [
        MCP_TOOL for t in trace if t.startswith(("FastMCP::", "PolicyCorrection#"))
    ]
    execution.skills_executed = trace
    execution.final_recommendation = final["final_explanation"]
    execution.confidence_score = final["anomaly_report"].get("anomaly_confidence", 0.0)
    execution.save()

    receipt = final["zk_receipt"]
    if receipt:  # vide quand le gouvernorat n'a pas de politique (NO_POLICY)
        OnChainZKReceipt.objects.update_or_create(
            agent_execution=execution,
            defaults={
                "zk_commitment_hash": receipt["zk_commitment_hash"],
                "public_inputs_json": receipt.get("public_inputs", {}),
                "tx_hash": receipt["tx_hash"],
                "block_number": receipt.get("block_number") or 0,
                "network_name": str(receipt.get("network", ""))[:32],
                "is_verified_on_chain": not receipt.get("simulated", False),
            },
        )
    return execution