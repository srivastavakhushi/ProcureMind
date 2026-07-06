"""
coordinator_agent.py

ProcureMind Coordinator — pure orchestration, no business logic.

Responsibilities (and ONLY these):
    1. Receive a PurchaseRequest.
    2. Invoke the Supplier Agent.
    3. Fan out to Finance / Warehouse / Risk agents concurrently.
    4. Wait for all three (fan-in via JoinNode).
    5. Merge their structured outputs into one ProcurementDecision.
    6. Resolve conflicts using the rules the project owner specified
       (finance reject -> overall rejected, risk high -> recommend
       contingency plan, no warehouse capacity -> recommend delayed
       delivery). No cost comparison, no budget approval, no capacity
       math, no risk scoring happens here — that all lives in the
       specialist agents.

Architecture notes
-------------------
ADK 2.3 ships a graph-based Workflow Runtime (`google.adk.Workflow` +
`edges`) that supersedes hand-built ParallelAgent wiring for fan-out/fan-in.
The graph below is:

    START -> supplier_node
    supplier_node -> finance_node   -> join_node
    supplier_node -> warehouse_node -> join_node
    supplier_node -> risk_node      -> join_node
    join_node -> synthesis_node

`JoinNode` is the built-in fan-in barrier: it waits until every incoming
edge has produced an event before releasing execution to `synthesis_node`.

The Coordinator has no MCP tools and no database access, per spec.
It only reads keys out of shared session state.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from google.adk import Event, Workflow
from google.adk.workflow import JoinNode

from .finance_agent import finance_agent
from .risk_agent import risk_agent
from .schemas import ProcurementDecision, SpecialistError
from .supplier_agent import supplier_agent
from .warehouse_agent import warehouse_agent

logger = logging.getLogger("procuremind.coordinator")

# Session-state keys the workflow persists, per the required shared state:
# purchase_request, supplier_result, finance_result, warehouse_result,
# risk_result, final_decision.
STATE_KEY_PURCHASE_REQUEST = "purchase_request"
STATE_KEY_SUPPLIER_RESULT = "supplier_result"
STATE_KEY_FINANCE_RESULT = "finance_result"
STATE_KEY_WAREHOUSE_RESULT = "warehouse_result"
STATE_KEY_RISK_RESULT = "risk_result"
STATE_KEY_FINAL_DECISION = "final_decision"


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    """Read an attribute or dict key from a specialist result."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _extract_supplier_name(supplier_result: Any) -> Optional[str]:
    """Top-ranked supplier from SupplierComparisonResult, or explicit .supplier."""
    explicit = _attr(supplier_result, "supplier")
    if explicit:
        return explicit
    ranked = _attr(supplier_result, "ranked_suppliers") or []
    for entry in ranked:
        if _attr(entry, "rank") == 1:
            return _attr(entry, "supplier_name")
    if ranked:
        return _attr(ranked[0], "supplier_name")
    return None


def _extract_finance_status(finance_result: Any) -> Optional[str]:
    """Map Finance agent output to coordinator finance_status vocabulary."""
    explicit = _attr(finance_result, "finance_status")
    if explicit:
        return explicit
    approved = _attr(finance_result, "approved")
    if approved is True:
        return "approved"
    if approved is False:
        return "rejected"
    return None


def _extract_warehouse_status(warehouse_result: Any) -> Optional[str]:
    """Map Warehouse agent output to coordinator warehouse_status vocabulary."""
    explicit = _attr(warehouse_result, "warehouse_status")
    if explicit:
        return explicit
    data = _attr(warehouse_result, "data")
    status = _attr(warehouse_result, "status")
    storage_available = _attr(data, "storage_available")
    receiving_slot = _attr(data, "receiving_slot") or ""
    if status == "success" and storage_available and receiving_slot:
        return "reserved"
    if storage_available is False or status == "failed":
        return "no_capacity"
    if storage_available and not receiving_slot:
        return "partial"
    return None


def _extract_risk_status(risk_result: Any) -> Optional[str]:
    """Map Risk agent risk_score (0-10) to coordinator low/medium/high."""
    explicit = _attr(risk_result, "risk_status")
    if explicit:
        return explicit
    data = _attr(risk_result, "data")
    score = _attr(data, "risk_score")
    if score is None:
        return None
    if score <= 3:
        return "low"
    if score <= 6:
        return "medium"
    return "high"


def _safe_get(state: dict, key: str, agent_label: str, errors: list[SpecialistError]) -> Optional[Any]:
    """
    Read a specialist agent's result out of shared state without ever
    crashing the workflow or inventing a substitute value.

    If the key is missing (agent failed, timed out, or produced no
    output), record a SpecialistError and return None so the synthesis
    step can degrade gracefully instead of raising.
    """
    value = state.get(key)
    if value is None:
        errors.append(
            SpecialistError(
                agent=agent_label,
                error=f"No result found for '{key}'. The agent may have failed or not run.",
            )
        )
    return value


def synthesis_node(state: dict) -> Event:
    """
    Final synthesis step (Coordinator's only "decision-making"): merges the
    three specialist outputs plus the supplier selection into one
    ProcurementDecision. This function performs NO business analysis of
    its own — it only reads statuses already computed by the specialist
    agents and applies the merge/conflict rules specified for the
    Coordinator role.
    """
    errors: list[SpecialistError] = []

    supplier_result = _safe_get(state, STATE_KEY_SUPPLIER_RESULT, "SupplierAgent", errors)
    finance_result = _safe_get(state, STATE_KEY_FINANCE_RESULT, "FinanceAgent", errors)
    warehouse_result = _safe_get(state, STATE_KEY_WAREHOUSE_RESULT, "WarehouseAgent", errors)
    risk_result = _safe_get(state, STATE_KEY_RISK_RESULT, "RiskAgent", errors)

    supplier_name = _extract_supplier_name(supplier_result)
    finance_status = _extract_finance_status(finance_result)
    warehouse_status = _extract_warehouse_status(warehouse_result)
    risk_status = _extract_risk_status(risk_result)

    reasoning_parts: list[str] = []
    recommendation_parts: list[str] = []

    # --- Conflict resolution, exactly as specified for the Coordinator ---
    if errors:
        overall_status = "needs_review"
        reasoning_parts.append(
            "One or more specialist agents did not return a result; the decision "
            "below is incomplete and requires manual review."
        )
        recommendation_parts.append("Escalate to a human for manual review before proceeding.")
    else:
        if finance_status == "rejected":
            overall_status = "rejected"
            reasoning_parts.append("Finance rejected the budget for this request.")
            recommendation_parts.append("Do not proceed with procurement; revisit budget or scope.")
        else:
            overall_status = "approved"

        if supplier_name:
            reasoning_parts.append(f"Supplier '{supplier_name}' was selected by the Supplier Agent.")

        if finance_status == "approved":
            reasoning_parts.append("Budget approved by Finance.")
        elif finance_status == "conditional":
            reasoning_parts.append("Finance approved the budget conditionally.")
            if overall_status == "approved":
                overall_status = "needs_review"
                recommendation_parts.append("Review Finance's conditions before proceeding.")

        if warehouse_status == "reserved":
            reasoning_parts.append("Warehouse capacity is available and reserved.")
        elif warehouse_status == "no_capacity":
            reasoning_parts.append("Warehouse reports no available capacity.")
            recommendation_parts.append("Recommend delayed delivery until capacity frees up.")
            if overall_status == "approved":
                overall_status = "needs_review"
        elif warehouse_status == "partial":
            reasoning_parts.append("Warehouse can only partially fulfill this request.")
            recommendation_parts.append("Consider a split or delayed delivery.")
            if overall_status == "approved":
                overall_status = "needs_review"

        if risk_status == "low":
            reasoning_parts.append("Supply-chain risk assessed as low.")
        elif risk_status == "medium":
            reasoning_parts.append("Supply-chain risk assessed as medium.")
            recommendation_parts.append("Monitor supplier risk indicators during fulfillment.")
        elif risk_status == "high":
            reasoning_parts.append("Supply-chain risk assessed as high.")
            recommendation_parts.append("Recommend a contingency plan (backup supplier) before proceeding.")
            if overall_status == "approved":
                overall_status = "needs_review"

    if not recommendation_parts:
        recommendation_parts.append("Proceed with procurement.")

    decision = ProcurementDecision(
        supplier=supplier_name,
        finance_status=finance_status,
        warehouse_status=warehouse_status,
        risk_status=risk_status,
        overall_status=overall_status,
        reasoning=" ".join(reasoning_parts) if reasoning_parts else "No specialist data available.",
        recommendation=" ".join(recommendation_parts),
        errors=errors,
    )

    state[STATE_KEY_FINAL_DECISION] = decision
    logger.info("ProcureMind decision synthesized: overall_status=%s", overall_status)

    return Event(output=decision)


join_node = JoinNode(name="specialist_join")

root_agent = Workflow(
    name="procuremind_coordinator",
    edges=[
        ("START", supplier_agent),
        (supplier_agent, finance_agent, join_node),
        (supplier_agent, warehouse_agent, join_node),
        (supplier_agent, risk_agent, join_node),
        (join_node, synthesis_node),
    ],
)
