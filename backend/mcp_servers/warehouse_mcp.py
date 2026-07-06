"""
warehouse_mcp.py — Warehouse MCP server.

Exposes warehouse capacity data as MCP tools so the (future) Warehouse
Operations Agent can connect to this server via ADK's MCPToolset instead
of calling SQLite directly. This file has no ADK / LLM dependency at all
— it only speaks the MCP protocol, on top of the shared data layer in
db.py.

Tools exposed:
    - get_capacity(...)   -> current capacity/reservation state for a
                             warehouse on a given receiving date
    - reserve_slot(...)   -> reserve receiving capacity for an inbound
                             shipment of a given SKU/quantity

Dock note:
    The `warehouse_capacity` table (see db.py) tracks capacity_units and
    reserved_units per warehouse/date, but has no notion of individual
    loading docks — there's no docks table to query. Rather than invent
    one in the schema, this server approximates dock availability from
    the existing capacity numbers: each warehouse is treated as having a
    small fixed set of docks that split its total capacity evenly, and
    the "next" dock is whichever one still has headroom. This is derived
    entirely in this file from data db.py already returns — it does not
    touch SQLite directly and does not duplicate any DB logic.

Run standalone (stdio transport, the default MCP transport for local
subprocess servers):
    python warehouse_mcp.py

Run the test suite against it as a real client/server pair:
    python test_warehouse_mcp.py
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any, Optional

# db.py lives one directory up (backend/db.py); make it importable regardless
# of the working directory this script is launched from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import db  # noqa: E402  (import after sys.path fix-up, intentional)

from mcp.server.fastmcp import FastMCP

# A descriptive server name — this is what shows up when an ADK agent
# introspects the MCP server it's connected to.
mcp = FastMCP("procuremind-warehouse-mcp")

# Fixed stand-in set of loading docks per warehouse. The schema has no
# docks table, so dock names/counts live here rather than in the DB —
# see the "Dock note" in the module docstring above.
DOCK_NAMES = ["Dock A", "Dock B", "Dock C"]


def _dock_status(capacity_units: int, reserved_units: int) -> tuple[bool, Optional[str]]:
    """
    Derive (dock_available, available_dock) from raw capacity numbers.

    Splits total capacity evenly across DOCK_NAMES and reports the first
    dock that still has unreserved headroom. Returns (False, None) once
    the slot is fully booked or has no capacity at all.
    """
    if capacity_units <= 0 or reserved_units >= capacity_units:
        return False, None

    docks_total = len(DOCK_NAMES)
    per_dock_capacity = capacity_units / docks_total
    dock_index = min(int(reserved_units // per_dock_capacity), docks_total - 1)
    return True, DOCK_NAMES[dock_index]


@mcp.tool()
def get_capacity(warehouse_name: str, slot_date: str) -> dict[str, Any]:
    """
    Get the receiving capacity state for a warehouse on a given date.

    Args:
        warehouse_name: The warehouse's name, e.g. "Central Distribution
            Hub" or "West Coast Facility".
        slot_date: The receiving date to check, as an ISO date string
            (YYYY-MM-DD).

    Returns:
        A dict with warehouse_name, capacity, reserved, available_capacity,
        dock_available, and available_dock — or an "error" key if no
        capacity record exists for that warehouse/date.
    """
    record = db.get_capacity(warehouse_name, slot_date)
    if record is None:
        return {
            "error": f"No capacity record found for '{warehouse_name}' on {slot_date}."
        }

    dock_available, available_dock = _dock_status(
        record["capacity_units"], record["reserved_units"]
    )

    return {
        "warehouse_name": record["warehouse_name"],
        "capacity": record["capacity_units"],
        "reserved": record["reserved_units"],
        "available_capacity": record["available_units"],
        "dock_available": dock_available,
        "available_dock": available_dock,
    }


@mcp.tool()
def reserve_slot(
    warehouse_name: str, slot_date: str, sku: str, quantity: int
) -> dict[str, Any]:
    """
    Reserve receiving capacity at a warehouse for an inbound shipment.

    Args:
        warehouse_name: The warehouse's name, e.g. "Central Distribution
            Hub" or "West Coast Facility".
        slot_date: The receiving date to reserve against, as an ISO date
            string (YYYY-MM-DD).
        sku: The SKU being received, e.g. "SKU-1001". Echoed back in the
            response for the caller's own record-keeping; not itself
            stored against the reservation.
        quantity: Number of units to reserve. Must be a positive integer.

    Returns:
        A dict with success, dock, reservation_id, and reason. On
        success, dock is the assigned loading dock and reservation_id is
        a freshly generated identifier for this booking. On failure
        (invalid quantity, unknown warehouse/date, insufficient capacity,
        or no dock free), success is False, dock and reservation_id are
        None, and reason explains why.
    """
    if quantity <= 0:
        return {
            "success": False,
            "dock": None,
            "reservation_id": None,
            "reason": "quantity must be a positive integer.",
        }

    record = db.get_capacity(warehouse_name, slot_date)
    if record is None:
        return {
            "success": False,
            "dock": None,
            "reservation_id": None,
            "reason": f"No capacity record found for '{warehouse_name}' on {slot_date}.",
        }

    # Determine the dock this reservation would use based on the current
    # (pre-reservation) state, before attempting to book the units.
    dock_available, available_dock = _dock_status(
        record["capacity_units"], record["reserved_units"]
    )
    if not dock_available:
        return {
            "success": False,
            "dock": None,
            "reservation_id": None,
            "reason": (
                f"No dock available for '{warehouse_name}' on {slot_date}; "
                "capacity is fully allocated."
            ),
        }

    try:
        db.reserve_slot(warehouse_name, slot_date, quantity)
    except ValueError as exc:
        return {
            "success": False,
            "dock": None,
            "reservation_id": None,
            "reason": str(exc),
        }

    return {
        "success": True,
        "dock": available_dock,
        "reservation_id": f"RES-{uuid.uuid4().hex[:8].upper()}",
        "reason": "Reservation confirmed.",
        "warehouse_name": warehouse_name,
        "slot_date": slot_date,
        "sku": sku,
        "quantity": quantity,
    }


if __name__ == "__main__":
    # Ensure the shared database exists and is seeded before serving requests,
    # so this server can be started standalone (e.g. by `adk web` or a test
    # harness) without depending on another process having run first.
    db.init_and_seed()

    # stdio is the standard MCP transport for a locally-spawned subprocess
    # server, which is how ADK's MCPToolset connects to it by default.
    mcp.run(transport="stdio")
