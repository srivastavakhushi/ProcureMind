"""
test_warehouse_mcp.py — Integration test for the Warehouse MCP server.

This does NOT call the Python functions in warehouse_mcp.py directly.
It spawns warehouse_mcp.py as a real subprocess and talks to it over the
actual MCP protocol (stdio transport), exactly the way ADK's MCPToolset
will. That's the only way to be confident the server is genuinely
MCP-compliant rather than just "a module with matching function names."

Run:
    python test_warehouse_mcp.py
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_SCRIPT = Path(__file__).resolve().parent / "warehouse_mcp.py"

# Mirrors the seed data in db.py's _seed_warehouse_capacity(): 14 days of
# receiving slots starting today, for these two warehouses, with a subset
# of offsets pre-reserved at capacity // 3 for realism.
CENTRAL = "Central Distribution Hub"
CENTRAL_CAPACITY = 1000
WEST_COAST = "West Coast Facility"
PRE_RESERVED_OFFSETS = (1, 3, 4, 8)

PASS = "\u2713"
FAIL = "\u2717"
_failures: list[str] = []


def _slot_date(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def _extract_json(result) -> object:
    """
    Pull the actual return value out of an MCP CallToolResult.

    FastMCP populates `structuredContent` from the tool's return value and
    type annotation. Since both warehouse_mcp tools return plain dicts,
    structuredContent already comes back as that dict directly — no
    {"result": [...]} unwrapping is needed (that only applies to
    list-returning tools). The `content` text blocks are also present but
    are the human-readable/legacy channel; structuredContent is the
    reliable machine-readable one to assert against.
    """
    return result.structuredContent


def check(label: str, condition: bool, detail: str = "") -> None:
    status = PASS if condition else FAIL
    print(f"  [{status}] {label}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        _failures.append(label)


async def run_tests() -> None:
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # ---------------------------------------------------------- #
            print("\n[tool discovery]")
            tools_response = await session.list_tools()
            tool_names = {t.name for t in tools_response.tools}
            check(
                "both tools are registered",
                {"get_capacity", "reserve_slot"} <= tool_names,
                f"got {tool_names}",
            )

            # ---------------------------------------------------------- #
            print("\n[get_capacity — untouched slot]")
            # Offset 0 (today) is not in PRE_RESERVED_OFFSETS, so it should
            # start out fully unreserved.
            result = await session.call_tool(
                "get_capacity", {"warehouse_name": CENTRAL, "slot_date": _slot_date(0)}
            )
            fresh = _extract_json(result)
            check("no error key present", "error" not in fresh, str(fresh))
            check("capacity matches seed value", fresh["capacity"] == CENTRAL_CAPACITY)
            check("reserved is 0", fresh["reserved"] == 0)
            check(
                "available_capacity == capacity - reserved",
                fresh["available_capacity"] == fresh["capacity"] - fresh["reserved"],
            )
            check("dock_available is True", fresh["dock_available"] is True)
            check("available_dock is a non-empty string", bool(fresh["available_dock"]))

            print("\n[get_capacity — pre-reserved slot]")
            # Offset 1 is pre-reserved at capacity // 3 in the seed data.
            result = await session.call_tool(
                "get_capacity", {"warehouse_name": CENTRAL, "slot_date": _slot_date(1)}
            )
            partial = _extract_json(result)
            check("reserved matches seeded partial booking", partial["reserved"] == CENTRAL_CAPACITY // 3)
            check(
                "available_capacity reflects the partial booking",
                partial["available_capacity"] == partial["capacity"] - partial["reserved"],
            )
            check("dock still available with room left", partial["dock_available"] is True)

            print("\n[get_capacity — different warehouse]")
            result = await session.call_tool(
                "get_capacity", {"warehouse_name": WEST_COAST, "slot_date": _slot_date(0)}
            )
            west = _extract_json(result)
            check("no error key present", "error" not in west, str(west))
            check("warehouse_name echoed back correctly", west["warehouse_name"] == WEST_COAST)

            print("\n[get_capacity — unknown warehouse/date]")
            result = await session.call_tool(
                "get_capacity", {"warehouse_name": "Nonexistent Depot", "slot_date": _slot_date(0)}
            )
            missing = _extract_json(result)
            check("returns an error key for unknown record", "error" in missing)

            # ---------------------------------------------------------- #
            print("\n[reserve_slot — happy path]")
            # Offset 2 is not in PRE_RESERVED_OFFSETS, so it starts fully open.
            happy_date = _slot_date(2)
            result = await session.call_tool(
                "reserve_slot",
                {
                    "warehouse_name": CENTRAL,
                    "slot_date": happy_date,
                    "sku": "SKU-1001",
                    "quantity": 100,
                },
            )
            reservation = _extract_json(result)
            check("success is True", reservation["success"] is True, str(reservation))
            check("dock assigned", bool(reservation["dock"]))
            check(
                "reservation_id looks like a generated id",
                isinstance(reservation["reservation_id"], str)
                and reservation["reservation_id"].startswith("RES-"),
            )
            check("reason explains success", reservation["reason"] != "")
            check("sku echoed back", reservation["sku"] == "SKU-1001")
            check("quantity echoed back", reservation["quantity"] == 100)

            print("\n[reserve_slot — capacity reflects the new reservation]")
            result = await session.call_tool(
                "get_capacity", {"warehouse_name": CENTRAL, "slot_date": happy_date}
            )
            after = _extract_json(result)
            check("reserved increased by the reserved quantity", after["reserved"] == 100)
            check(
                "available_capacity decreased accordingly",
                after["available_capacity"] == CENTRAL_CAPACITY - 100,
            )

            print("\n[reserve_slot — invalid quantity]")
            result = await session.call_tool(
                "reserve_slot",
                {
                    "warehouse_name": CENTRAL,
                    "slot_date": _slot_date(5),
                    "sku": "SKU-1001",
                    "quantity": 0,
                },
            )
            bad_qty = _extract_json(result)
            check("success is False for zero quantity", bad_qty["success"] is False)
            check("dock is None on failure", bad_qty["dock"] is None)
            check("reservation_id is None on failure", bad_qty["reservation_id"] is None)
            check("reason explains the quantity error", "quantity" in bad_qty["reason"])

            print("\n[reserve_slot — unknown warehouse/date]")
            result = await session.call_tool(
                "reserve_slot",
                {
                    "warehouse_name": "Nonexistent Depot",
                    "slot_date": _slot_date(0),
                    "sku": "SKU-1001",
                    "quantity": 10,
                },
            )
            bad_wh = _extract_json(result)
            check("success is False for unknown warehouse", bad_wh["success"] is False)
            check("reason mentions no capacity record", "No capacity record" in bad_wh["reason"])

            print("\n[reserve_slot — insufficient capacity]")
            # Offset 6 starts fully open at capacity; request far more than
            # is available so the underlying db.reserve_slot() raises.
            result = await session.call_tool(
                "reserve_slot",
                {
                    "warehouse_name": CENTRAL,
                    "slot_date": _slot_date(6),
                    "sku": "SKU-1001",
                    "quantity": CENTRAL_CAPACITY + 500,
                },
            )
            over_capacity = _extract_json(result)
            check("success is False when requesting more than available", over_capacity["success"] is False)
            check("reason mentions insufficient capacity", "Insufficient capacity" in over_capacity["reason"])


def main() -> None:
    print(f"Testing Warehouse MCP server at {SERVER_SCRIPT}")
    asyncio.run(run_tests())

    print("\n" + "=" * 60)
    if _failures:
        print(f"{FAIL} {len(_failures)} check(s) failed:")
        for f in _failures:
            print(f"   - {f}")
        sys.exit(1)
    else:
        print(f"{PASS} All checks passed.")


if __name__ == "__main__":
    main()
