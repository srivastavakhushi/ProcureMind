"""
test_supplier_mcp.py — Integration test for the Supplier MCP server.

This does NOT call the Python functions in supplier_mcp.py directly.
It spawns supplier_mcp.py as a real subprocess and talks to it over the
actual MCP protocol (stdio transport), exactly the way ADK's MCPToolset
will. That's the only way to be confident the server is genuinely
MCP-compliant rather than just "a module with matching function names."

Run:
    python test_supplier_mcp.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_SCRIPT = Path(__file__).resolve().parent / "supplier_mcp.py"

PASS = "\u2713"
FAIL = "\u2717"
_failures: list[str] = []


def _extract_json(result) -> object:
    """
    Pull the actual return value out of an MCP CallToolResult.

    FastMCP populates `structuredContent` from the tool's return value and
    type annotation. Dict-returning tools come back as that dict directly;
    list-returning tools get wrapped as {"result": [...]} because JSON-RPC
    results must be objects, not bare arrays — so unwrap that one case.
    The `content` text blocks are also present (one block per list item,
    or one block for a dict) but are the human-readable/legacy channel;
    structuredContent is the reliable machine-readable one to assert against.
    """
    structured = result.structuredContent
    if isinstance(structured, dict) and set(structured.keys()) == {"result"}:
        return structured["result"]
    return structured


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
                "all three tools are registered",
                {"list_suppliers", "get_supplier_pricing", "get_supplier_history"}
                <= tool_names,
                f"got {tool_names}",
            )

            # ---------------------------------------------------------- #
            print("\n[list_suppliers — no filter]")
            result = await session.call_tool("list_suppliers", {})
            suppliers = _extract_json(result)
            check("returns a non-empty list", isinstance(suppliers, list) and len(suppliers) > 0)
            check("returns all 12 seeded suppliers", len(suppliers) == 12, f"got {len(suppliers)}")
            check(
                "each record has expected fields",
                all(
                    {"id", "name", "category", "unit_price", "lead_time_days",
                     "reliability_score"} <= s.keys()
                    for s in suppliers
                ),
            )

            print("\n[list_suppliers — category filter]")
            result = await session.call_tool("list_suppliers", {"category": "electronics"})
            electronics = _extract_json(result)
            check("filters to only electronics", all(s["category"] == "electronics" for s in electronics))
            check("filtered list is smaller than full list", len(electronics) < len(suppliers))
            prices = [s["unit_price"] for s in electronics]
            check("results sorted by price ascending", prices == sorted(prices))

            print("\n[list_suppliers — unknown category]")
            result = await session.call_tool("list_suppliers", {"category": "nonexistent_category"})
            empty = _extract_json(result)
            check("unknown category returns empty list, not an error", empty == [])

            # ---------------------------------------------------------- #
            print("\n[get_supplier_pricing — happy path]")
            sample_id = suppliers[0]["id"]
            result = await session.call_tool(
                "get_supplier_pricing", {"supplier_id": sample_id, "quantity": 500}
            )
            pricing = _extract_json(result)
            check("no error key present", "error" not in pricing, str(pricing))
            check(
                "estimated_total_cost == unit_price * quantity",
                abs(pricing["estimated_total_cost"] - pricing["unit_price"] * 500) < 1e-6,
            )
            check("lead_time_days present", "lead_time_days" in pricing)

            print("\n[get_supplier_pricing — default quantity]")
            result = await session.call_tool("get_supplier_pricing", {"supplier_id": sample_id})
            default_qty = _extract_json(result)
            check("defaults quantity to 1", default_qty["quantity"] == 1)

            print("\n[get_supplier_pricing — invalid supplier id]")
            result = await session.call_tool(
                "get_supplier_pricing", {"supplier_id": 999999, "quantity": 10}
            )
            bad = _extract_json(result)
            check("returns an error key for unknown supplier", "error" in bad)

            print("\n[get_supplier_pricing — invalid quantity]")
            result = await session.call_tool(
                "get_supplier_pricing", {"supplier_id": sample_id, "quantity": 0}
            )
            bad_qty = _extract_json(result)
            check("returns an error key for zero quantity", "error" in bad_qty)

            # ---------------------------------------------------------- #
            print("\n[get_supplier_history — supplier with delay events]")
            # Seed data guarantees "Shenzhen Fast Supply" (id likely 8) has an
            # active delay event; find it by name via list_suppliers instead
            # of hardcoding the id, so this test stays correct if seed order changes.
            shenzhen = next(s for s in suppliers if s["name"] == "Shenzhen Fast Supply")
            result = await session.call_tool(
                "get_supplier_history", {"supplier_id": shenzhen["id"]}
            )
            history = _extract_json(result)
            check("no error key present", "error" not in history, str(history))
            check("supplier profile embedded", history["supplier"]["id"] == shenzhen["id"])
            check("delay_events is a list", isinstance(history["delay_events"], list))
            check("summary rollup present", {"total_recorded_events", "active_events",
                                              "average_delay_days"} <= history["summary"].keys())
            check(
                "at least one recorded event for this supplier",
                history["summary"]["total_recorded_events"] >= 1,
            )

            print("\n[get_supplier_history — supplier with no delay events]")
            clean_supplier = next(
                s for s in suppliers if s["name"] == "EuroTech Parts"
            )
            result = await session.call_tool(
                "get_supplier_history", {"supplier_id": clean_supplier["id"]}
            )
            clean_history = _extract_json(result)
            check("empty history still returns valid structure", clean_history["delay_events"] == [])
            check("average_delay_days is 0.0 with no events",
                  clean_history["summary"]["average_delay_days"] == 0.0)

            print("\n[get_supplier_history — invalid supplier id]")
            result = await session.call_tool("get_supplier_history", {"supplier_id": 999999})
            bad_history = _extract_json(result)
            check("returns an error key for unknown supplier", "error" in bad_history)


def main() -> None:
    print(f"Testing Supplier MCP server at {SERVER_SCRIPT}")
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
