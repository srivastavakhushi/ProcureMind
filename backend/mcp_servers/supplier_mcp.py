"""
supplier_mcp.py — Supplier MCP server.

Exposes supplier data as MCP tools so the (future) Supplier Intelligence
Agent can connect to this server via ADK's MCPToolset instead of calling
SQLite directly. This file has no ADK / LLM dependency at all — it only
speaks the MCP protocol, on top of the shared data layer in db.py.

Tools exposed:
    - list_suppliers(category)        -> browse/filter the supplier catalog
    - get_supplier_pricing(...)       -> price a specific quantity from one supplier
    - get_supplier_history(...)       -> a supplier's reliability/delay track record

Run standalone (stdio transport, the default MCP transport for local
subprocess servers):
    python supplier_mcp.py

Run the test suite against it as a real client/server pair:
    python test_supplier_mcp.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

# db.py lives one directory up (backend/db.py); make it importable regardless
# of the working directory this script is launched from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import db  # noqa: E402  (import after sys.path fix-up, intentional)

from mcp.server.fastmcp import FastMCP

# A descriptive server name — this is what shows up when an ADK agent
# introspects the MCP server it's connected to.
mcp = FastMCP("procuremind-supplier-mcp")


@mcp.tool()
def list_suppliers(category: Optional[str] = None) -> list[dict[str, Any]]:
    """
    List suppliers in the catalog, optionally filtered by category.

    Args:
        category: Optional category filter, e.g. "electronics",
            "raw_materials", or "packaging". Omit to list all suppliers.

    Returns:
        A list of supplier records, each containing id, name, category,
        region, unit_price, lead_time_days, quality_rating, and
        reliability_score. Sorted by price ascending when a category is
        given, alphabetically otherwise.
    """
    if category:
        return db.get_suppliers_by_category(category)
    return db.get_all_suppliers()


@mcp.tool()
def get_supplier_pricing(supplier_id: int, quantity: int = 1) -> dict[str, Any]:
    """
    Get a priced quote from a specific supplier for a given quantity.

    Args:
        supplier_id: The supplier's numeric id (see list_suppliers()).
        quantity: Number of units being priced. Defaults to 1.

    Returns:
        A dict with unit_price, quantity, estimated_total_cost,
        lead_time_days, and currency — or an "error" key if the
        supplier id doesn't exist or quantity is invalid.
    """
    if quantity <= 0:
        return {"error": "quantity must be a positive integer."}

    supplier = db.get_supplier_by_id(supplier_id)
    if supplier is None:
        return {"error": f"No supplier found with id {supplier_id}."}

    unit_price = supplier["unit_price"]
    total_cost = round(unit_price * quantity, 2)

    return {
        "supplier_id": supplier["id"],
        "supplier_name": supplier["name"],
        "unit_price": unit_price,
        "quantity": quantity,
        "estimated_total_cost": total_cost,
        "lead_time_days": supplier["lead_time_days"],
        "currency": "USD",
    }


@mcp.tool()
def get_supplier_history(supplier_id: int) -> dict[str, Any]:
    """
    Get a supplier's track record: profile plus its full delay/incident
    history, so an agent can reason about reliability rather than only
    current price.

    Args:
        supplier_id: The supplier's numeric id (see list_suppliers()).

    Returns:
        A dict with the supplier's profile, its quality_rating and
        reliability_score, a chronological list of delay events (both
        resolved and active), and a small rollup summary — or an
        "error" key if the supplier id doesn't exist.
    """
    supplier = db.get_supplier_by_id(supplier_id)
    if supplier is None:
        return {"error": f"No supplier found with id {supplier_id}."}

    events = db.get_delay_events_for_supplier(supplier_id, include_resolved=True)
    active_events = [e for e in events if e["active"] == 1]
    avg_delay_days = (
        round(sum(e["delay_days"] for e in events) / len(events), 1) if events else 0.0
    )

    return {
        "supplier": supplier,
        "delay_events": events,
        "summary": {
            "total_recorded_events": len(events),
            "active_events": len(active_events),
            "average_delay_days": avg_delay_days,
        },
    }


if __name__ == "__main__":
    # Ensure the shared database exists and is seeded before serving requests,
    # so this server can be started standalone (e.g. by `adk web` or a test
    # harness) without depending on another process having run first.
    db.init_and_seed()

    # stdio is the standard MCP transport for a locally-spawned subprocess
    # server, which is how ADK's MCPToolset connects to it by default.
    mcp.run(transport="stdio")
