"""Agent TuniSovereign : vrai graphe LangGraph (StateGraph).

    intake_darja -> anomaly_check -> allocate_quota --(pas de politique)--> explain
                                        |
                                        v
                                validate_policy <---- correct_quota
                                        |                  ^
                                        +--(quota depasse, < 3 essais)
                                        |
                                        v (quota respecte, ou 3 essais atteints)
                                        settle -> explain -> fin

Signature et cles de sortie identiques a l'ancienne fonction sequentielle,
plus `status` (OK, CORRECTED, NO_POLICY) et `correction_iterations`.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import math
import os
import sys
from typing import List, TypedDict

from langgraph.graph import END, START, StateGraph

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent.skills.tunisovereign_skills import (  # noqa: E402
    DarjaDialectParserSkill,
    TelemetryAnomalySkill,
)
from contracts.web3_zk_client import anchor_commitment_on_anvil  # noqa: E402
from mcp_server.tunisovereign_mcp import calculate_sovereign_quota_allocation  # noqa: E402
from agent.llm_provider import generate_explanation  # noqa: E402

MAX_CORRECTIONS = 3
MCP_TRACE = "FastMCP::calculate_sovereign_quota_allocation"


class SovereignAgentState(TypedDict):
    thread_id: str
    node_code: str
    darja_input: str
    moisture_pct: float
    temp_c: float
    flow_l_min: float
    parsed_intent: dict
    anomaly_report: dict
    mcp_allocation: dict
    zk_receipt: dict
    skills_trace: List[str]
    final_explanation: str
    status: str                  # OK, CORRECTED ou NO_POLICY
    correction_iterations: int   # nombre de corrections du quota (0 a 3)


# ---------------------------------------------------------------- noeuds

def intake_darja(state: SovereignAgentState) -> dict:
    skill = DarjaDialectParserSkill()
    return {
        "parsed_intent": skill.execute(state["darja_input"]),
        "skills_trace": state["skills_trace"] + [skill.skill_name],
    }


def anomaly_check(state: SovereignAgentState) -> dict:
    skill = TelemetryAnomalySkill()
    return {
        "anomaly_report": skill.execute(
            state["moisture_pct"], state["temp_c"], state["flow_l_min"]
        ),
        "skills_trace": state["skills_trace"] + [skill.skill_name],
    }


def allocate_quota(state: SovereignAgentState) -> dict:
    intent = state["parsed_intent"]
    try:
        allocation = calculate_sovereign_quota_allocation(
            governorate=intent["governorate"],
            current_metric_value=state["moisture_pct"],
            ambient_temp_c=state["temp_c"],
            requested_units=intent["requested_units"],
        )
    except ValueError as exc:
        # Seul "gouvernorat sans politique" est gere ici ; une entree invalide
        # (humidite hors 0-100, etc.) reste une vraie erreur.
        if not str(exc).startswith("Unknown governorate"):
            raise
        return {
            "status": "NO_POLICY",
            "mcp_allocation": {"governorate": intent["governorate"], "error": str(exc)},
            "skills_trace": state["skills_trace"] + [MCP_TRACE + " (no policy)"],
        }
    return {
        "mcp_allocation": allocation,
        "skills_trace": state["skills_trace"] + [MCP_TRACE],
    }


def validate_policy(state: SovereignAgentState) -> dict:
    """Porte de politique. Elle ne change rien : c'est route_after_validation
    qui decide (regler, corriger, ou regler en plafonnant au quota)."""
    return {}


def correct_quota(state: SovereignAgentState) -> dict:
    """Ramene la proposition au quota : on reduit la demande dans la meme
    proportion, arrondie vers le bas, puis on rappelle le tool MCP."""
    allocation = state["mcp_allocation"]
    attempt = state["correction_iterations"] + 1
    quota = allocation["max_daily_quota"]
    previous = allocation["recommended_units"]
    reduced_request = math.floor(
        allocation["requested_units"] * (quota / previous) * 100
    ) / 100
    revised = calculate_sovereign_quota_allocation(
        governorate=state["parsed_intent"]["governorate"],
        current_metric_value=state["moisture_pct"],
        ambient_temp_c=state["temp_c"],
        requested_units=reduced_request,
    )
    note = (f"PolicyCorrection#{attempt}: {previous} -> "
            f"{revised['recommended_units']} (quota {quota})")
    return {
        "mcp_allocation": revised,
        "correction_iterations": attempt,
        "skills_trace": state["skills_trace"] + [note],
    }


def settle(state: SovereignAgentState) -> dict:
    allocation = state["mcp_allocation"]
    quota = math.floor(allocation["max_daily_quota"])
    # Unites entieres (le contrat n'accepte que des entiers), jamais au-dessus du quota.
    approved = min(math.floor(allocation["recommended_units"]), quota)
    trace = list(state["skills_trace"])
    if allocation["recommended_units"] > quota:
        trace.append(f"PolicyClamp: {allocation['recommended_units']} -> {approved}")
    receipt = anchor_commitment_on_anvil(
        node_code=state["node_code"],
        governorate=state["parsed_intent"]["governorate"],
        agent_thread_id=state["thread_id"],
        approved_units=float(approved),
        max_quota=float(quota),
    )
    trace.append("ZKClient::anchor_commitment_on_anvil")
    return {
        "zk_receipt": receipt,
        "skills_trace": trace,
        "status": "CORRECTED" if state["correction_iterations"] > 0 else "OK",
    }


def explain(state: SovereignAgentState) -> dict:
    gov = state["parsed_intent"]["governorate"]
    anomaly = state["anomaly_report"]
    head = (
        f"Parsed Darja request for {gov} (Node {state['node_code']}). "
        f"Anomaly status: {anomaly['severity']} "
        f"(confidence={anomaly['anomaly_confidence']}). "
    )
    if state["status"] == "NO_POLICY":
        text = head + (f"No quota policy exists for {gov}: no allocation was "
                       f"computed and nothing was settled.")
    else:
        allocation = state["mcp_allocation"]
        receipt = state["zk_receipt"]
        text = head + (
            f"MCP recommended {allocation['recommended_units']} units "
            f"(within quota: {allocation['within_quota']}, "
            f"max quota: {allocation['max_daily_quota']}). "
        )
        if state["correction_iterations"]:
            text += (f"Proposal corrected to the quota in "
                     f"{state['correction_iterations']} step(s). ")
        text += (
            f"Anchored ZK Commitment {receipt['zk_commitment_hash'][:18]}... "
            f"in Tx {receipt['tx_hash'][:18]}..."
        )
        if receipt.get("simulated"):
            text += " [simulated: blockchain offline]"

    explanation, provider = generate_explanation(text)
    return {
        "final_explanation": explanation,
        "skills_trace": state["skills_trace"] + [f"LLM::{provider}"],
    }


# ---------------------------------------------------------------- routage

def route_after_allocation(state: SovereignAgentState) -> str:
    return "explain" if state["status"] == "NO_POLICY" else "validate_policy"


def route_after_validation(state: SovereignAgentState) -> str:
    if state["mcp_allocation"]["within_quota"]:
        return "settle"
    if state["correction_iterations"] < MAX_CORRECTIONS:
        return "correct_quota"
    return "settle"  # plafond de 3 corrections atteint : settle plafonne au quota


def build_graph(checkpointer=None):
    graph = StateGraph(SovereignAgentState)
    graph.add_node("intake_darja", intake_darja)
    graph.add_node("anomaly_check", anomaly_check)
    graph.add_node("allocate_quota", allocate_quota)
    graph.add_node("validate_policy", validate_policy)
    graph.add_node("correct_quota", correct_quota)
    graph.add_node("settle", settle)
    graph.add_node("explain", explain)

    graph.add_edge(START, "intake_darja")
    graph.add_edge("intake_darja", "anomaly_check")
    graph.add_edge("anomaly_check", "allocate_quota")
    graph.add_conditional_edges("allocate_quota", route_after_allocation,
                                {"explain": "explain", "validate_policy": "validate_policy"})
    graph.add_conditional_edges("validate_policy", route_after_validation,
                                {"settle": "settle", "correct_quota": "correct_quota"})
    graph.add_edge("correct_quota", "validate_policy")
    graph.add_edge("settle", "explain")
    graph.add_edge("explain", END)
    return graph.compile(checkpointer=checkpointer)


GRAPH = build_graph()


def run_sovereign_agent_loop(initial_state: SovereignAgentState,
                            trigger_source: str = "DARJA_REQUEST",
                            persist: bool = True) -> SovereignAgentState:
    """Meme signature qu'avant (deux options en plus). Renvoie l'etat final du graphe.

    persist=True : journal AgentLoopExecution + recu, et point de reprise PostgreSQL
    (une reprise par thread_id, voir resume_thread).
    """
    state = dict(initial_state)
    state["skills_trace"] = []
    state["status"] = "OK"
    state["correction_iterations"] = 0
    if not persist:
        return GRAPH.invoke(state)

    from agent import persistence  # import tardif : necessite Django pret

    execution = persistence.open_execution(state, trigger_source)
    with persistence.checkpointer() as saver:
        graph = build_graph(saver) if saver is not None else GRAPH
        final = graph.invoke(
            state, config={"configurable": {"thread_id": state["thread_id"]}}
        )
    persistence.close_execution(execution, final)
    return final


def resume_thread(thread_id: str):
    """Relit l'etat enregistre d'un thread (par exemple apres un redemarrage).
    Renvoie None si le thread est inconnu ou si le point de reprise est indisponible."""
    from agent import persistence

    with persistence.checkpointer() as saver:
        if saver is None:
            return None
        snapshot = build_graph(saver).get_state(
            {"configurable": {"thread_id": thread_id}}
        )
    return dict(snapshot.values) or None


if __name__ == "__main__":
    sample_state: SovereignAgentState = {
        "thread_id": "ds2-kasserine-2026-001",
        "node_code": "KAS-SBEITLA-PLOT-04",
        "darja_input": "Ya khouya fi Kasserine el sonda habtet 28% wel skhana 37 darja, lazmenna maa urgent!",
        "moisture_pct": 28.4,
        "temp_c": 37.2,
        "flow_l_min": 182.0,
        "parsed_intent": {},
        "anomaly_report": {},
        "mcp_allocation": {},
        "zk_receipt": {},
        "skills_trace": [],
        "final_explanation": "",
        "status": "OK",
        "correction_iterations": 0,
    }
    out = run_sovereign_agent_loop(sample_state)
    print(out["final_explanation"])
    print("status:", out["status"], "| trace:", out["skills_trace"])