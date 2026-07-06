"""
risk_mcp.py — Risk MCP server.

Exposes supplier risk signals as MCP tools so the (future) Supplier Risk
Agent can connect to this server via ADK's MCPToolset instead of calling
SQLite directly. This file has no ADK / LLM dependency at all — it only
speaks the MCP protocol, on top of the shared data layer in db.py.

Tools exposed:
    - get_delay_signals(...)              -> current risk score + active delay signals for a supplier
    - recommend_alternative_supplier(...)  -> the best same-category swap-in if a supplier is at risk

Run standalone (stdio transport, the default MCP transport for local
subprocess servers):
    python risk_mcp.py

Run the test suite against it as a real client/server pair:
    python test_risk_mcp.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# db.py lives one directory up (backend/db.py); make it importable regardless
# of the working directory this script is launched from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import db  # noqa: E402  (import after sys.path fix-up, intentional)

from mcp.server.fastmcp import FastMCP

# A descriptive server name — this is what shows up when an ADK agent
# introspects the MCP server it's connected to.
mcp = FastMCP("procuremind-risk-mcp")


# --------------------------------------------------------------------------- #
# Internal scoring helpers (not exposed as MCP tools themselves)
# --------------------------------------------------------------------------- #

def _risk_score(reliability_score: float, active_events: list[dict[str, Any]]) -> int:
    """
    Combine a supplier's baseline reliability with how much active delay it
    is currently carrying into a single 0-10 risk score (0 = no risk,
    10 = highest risk).

    Baseline: an unreliable supplier (low reliability_score) starts higher
    on the scale even with no active events. On top of that, every active
    delay event adds risk proportional to how long the delay is running.
    """
    baseline = (1 - reliability_score) * 10
    active_delay_days = sum(e["delay_days"] for e in active_events)
    delay_contribution = min(active_delay_days / 3, 4)
    return round(min(10, baseline + delay_contribution))


def _delay_reason(active_events: list[dict[str, Any]]) -> str:
    """Human-readable rollup of why a supplier is currently flagged as delayed."""
    if not active_events:
        return "No active delay events reported."
    return "; ".join(e["description"] for e in active_events)


# --------------------------------------------------------------------------- #
# MCP tools
# --------------------------------------------------------------------------- #

@mcp.tool()
def get_delay_signals(supplier_id: int) -> dict[str, Any]:
    """
    Get the current risk signal for a supplier: a 0-10 risk score, whether
    a delay is currently active, why, and the raw active events behind it.

    Args:
        supplier_id: The supplier's numeric id (see Supplier MCP's
            list_suppliers()).

    Returns:
        A dict with risk_score, delay_detected, delay_reason, and
        active_events — or an "error" key if the supplier id doesn't exist.
    """
    supplier = db.get_supplier_by_id(supplier_id)
    if supplier is None:
        return {"error": f"No supplier found with id {supplier_id}."}

    active_events = db.get_active_delay_events(supplier_id)

    return {
        "risk_score": _risk_score(supplier["reliability_score"], active_events),
        "delay_detected": len(active_events) > 0,
        "delay_reason": _delay_reason(active_events),
        "active_events": active_events,
    }


@mcp.tool()
def recommend_alternative_supplier(supplier_id: int) -> dict[str, Any]:
    """
    Recommend the best same-category alternative to a given supplier, for
    use when that supplier is flagged as at-risk.

    Candidates are drawn from the same category and ranked by a blend of:
        - higher reliability_score (weighted most heavily)
        - price close to the original supplier's unit_price (penalized by
          relative difference, not absolute, so the penalty is comparable
          across price tiers)
        - lower recent delay history (penalized by total delay days across
          that candidate's active delay events)

    Args:
        supplier_id: The at-risk supplier's numeric id (see Supplier MCP's
            list_suppliers()).

    Returns:
        A dict with alternative_supplier and reason — or an "error" key if
        the supplier id doesn't exist or no other supplier exists in its
        category.
    """
    supplier = db.get_supplier_by_id(supplier_id)
    if supplier is None:
        return {"error": f"No supplier found with id {supplier_id}."}

    candidates = [
        s
        for s in db.get_suppliers_by_category(supplier["category"])
        if s["id"] != supplier_id
    ]
    if not candidates:
        return {
            "error": f"No alternative supplier found in category '{supplier['category']}'."
        }

    def score(candidate: dict[str, Any]) -> float:
        price_diff_ratio = abs(candidate["unit_price"] - supplier["unit_price"]) / supplier["unit_price"]
        candidate_delay_days = sum(
            e["delay_days"] for e in db.get_active_delay_events(candidate["id"])
        )
        return (
            candidate["reliability_score"]
            - (price_diff_ratio * 0.5)
            - (candidate_delay_days * 0.01)
        )

    best = max(candidates, key=score)
    best_delay_days = sum(
        e["delay_days"] for e in db.get_active_delay_events(best["id"])
    )

    reason = (
        f"Higher reliability ({best['reliability_score']:.2f} vs "
        f"{supplier['reliability_score']:.2f}), comparable unit price "
        f"(${best['unit_price']:.2f} vs ${supplier['unit_price']:.2f}), and "
        + (
            "no active delay events"
            if best_delay_days == 0
            else f"lower active delay ({best_delay_days} days)"
        )
        + f", compared to {supplier['name']}."
    )

    return {
        "alternative_supplier": best["name"],
        "reason": reason,
    }


if __name__ == "__main__":
    # Ensure the shared database exists and is seeded before serving requests,
    # so this server can be started standalone (e.g. by `adk web` or a test
    # harness) without depending on another process having run first.
    db.init_and_seed()

    # stdio is the standard MCP transport for a locally-spawned subprocess
    # server, which is how ADK's MCPToolset connects to it by default.
    mcp.run(transport="stdio")
