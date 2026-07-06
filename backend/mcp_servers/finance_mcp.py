"""
finance_mcp.py — Finance MCP server.

Exposes budget data as MCP tools so the (future) Finance/Procurement Agent
can connect to this server via ADK's MCPToolset instead of calling SQLite
directly. This file has no ADK / LLM dependency at all — it only speaks
the MCP protocol, on top of the shared data layer in db.py.

Tools exposed:
    - get_budget_balance(department)                  -> current budget standing
    - approve_purchase(department, amount, purchase_id) -> approve/reject a spend

Run standalone (stdio transport, the default MCP transport for local
subprocess servers):
    python finance_mcp.py

Run the test suite against it as a real client/server pair:
    python test_finance_mcp.py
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
mcp = FastMCP("procuremind-finance-mcp")


@mcp.tool()
def get_budget_balance(department: str) -> dict[str, Any]:
    """
    Get a department's current budget standing for the current fiscal year.

    Args:
        department: The department name, e.g. "procurement", "engineering",
            "operations", or "logistics".

    Returns:
        A dict with department, total_budget, spent, and remaining_budget —
        or an "error" key if no budget record exists for that department.
    """
    budget = db.get_budget(department)
    if budget is None:
        return {"error": f"No budget record found for department '{department}'."}

    return {
        "department": budget["department"],
        "total_budget": budget["total_budget"],
        "spent": budget["spent"],
        "remaining_budget": budget["remaining"],
    }


@mcp.tool()
def approve_purchase(department: str, amount: float, purchase_id: str) -> dict[str, Any]:
    """
    Approve or reject a proposed purchase against a department's remaining
    budget, recording the expenditure if approved.

    Args:
        department: The department the spend is charged against.
        amount: The purchase amount being requested.
        purchase_id: Caller-supplied identifier for the purchase (e.g. a PO
            number), echoed back in the response so the caller can correlate
            this decision with its own records.

    Returns:
        A dict with approved, remaining_budget, purchase_id, and reasoning —
        or an "error" key if the amount is invalid or no budget record
        exists for the department.
    """
    if amount <= 0:
        return {"error": "amount must be a positive number."}

    # check_budget_availability() is read-only: it tells us whether the
    # spend *would* be approved without mutating anything, so a rejected
    # request never touches the budgets table.
    decision = db.check_budget_availability(department, amount)

    if not decision["approved"]:
        return {
            "approved": False,
            "purchase_id": purchase_id,
            "remaining_budget": decision["remaining"],
            "reasoning": decision["reason"],
        }

    # Only commit the expenditure once we know it's within budget.
    # record_expenditure() re-checks and raises if the budget would go
    # negative, guarding against a race between the check above and this
    # write under concurrent callers.
    try:
        result = db.record_expenditure(department, amount)
    except ValueError as exc:
        return {
            "approved": False,
            "purchase_id": purchase_id,
            "remaining_budget": decision["remaining"],
            "reasoning": str(exc),
        }

    return {
        "approved": True,
        "purchase_id": purchase_id,
        "remaining_budget": result["remaining"],
        "reasoning": "Within remaining budget.",
    }


if __name__ == "__main__":
    # Ensure the shared database exists and is seeded before serving requests,
    # so this server can be started standalone (e.g. by `adk web` or a test
    # harness) without depending on another process having run first.
    db.init_and_seed()

    # stdio is the standard MCP transport for a locally-spawned subprocess
    # server, which is how ADK's MCPToolset connects to it by default.
    mcp.run(transport="stdio")
