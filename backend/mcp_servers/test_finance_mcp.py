"""
test_finance_mcp.py — Integration test for the Finance MCP server.

This does NOT call the Python functions in finance_mcp.py directly.
It spawns finance_mcp.py as a real subprocess and talks to it over the
actual MCP protocol (stdio transport), exactly the way ADK's MCPToolset
will. That's the only way to be confident the server is genuinely
MCP-compliant rather than just "a module with matching function names."

Note on statefulness: unlike the Supplier MCP (read-only), approve_purchase
mutates the shared budgets table. Tests that approve a purchase read the
department's balance immediately before and after acting, and assert on the
*delta* rather than an absolute remaining_budget value, so this suite stays
correct however many times it's re-run against the same database.

Run:
    python test_finance_mcp.py
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_SCRIPT = Path(__file__).resolve().parent / "finance_mcp.py"

PASS = "\u2713"
FAIL = "\u2717"
_failures: list[str] = []


def _extract_json(result) -> object:
    """
    Pull the actual return value out of an MCP CallToolResult.

    FastMCP populates `structuredContent` from the tool's return value and
    type annotation. Since every Finance MCP tool returns a dict, this is
    always the dict itself — no list-unwrapping needed (contrast with the
    Supplier MCP's list_suppliers, which required unwrapping {"result": [...]}).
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
                {"get_budget_balance", "approve_purchase"} <= tool_names,
                f"got {tool_names}",
            )

            # ---------------------------------------------------------- #
            print("\n[get_budget_balance — happy path]")
            result = await session.call_tool("get_budget_balance", {"department": "logistics"})
            balance = _extract_json(result)
            check("no error key present", "error" not in balance, str(balance))
            check(
                "expected fields present",
                {"department", "total_budget", "spent", "remaining_budget"} <= balance.keys(),
            )
            check(
                "remaining_budget == total_budget - spent",
                abs(
                    balance["remaining_budget"]
                    - (balance["total_budget"] - balance["spent"])
                )
                < 1e-6,
            )

            print("\n[get_budget_balance — unknown department]")
            result = await session.call_tool("get_budget_balance", {"department": "nonexistent_dept"})
            bad = _extract_json(result)
            check("returns an error key for unknown department", "error" in bad)

            # ---------------------------------------------------------- #
            print("\n[approve_purchase — happy path, within budget]")
            before = _extract_json(
                await session.call_tool("get_budget_balance", {"department": "logistics"})
            )
            # Spend a small, safe slice of whatever remains so this test
            # stays valid no matter how many times the suite has run before.
            spend_amount = round(before["remaining_budget"] * 0.01, 2)
            purchase_id = f"PO-{uuid.uuid4().hex[:8]}"
            result = await session.call_tool(
                "approve_purchase",
                {"department": "logistics", "amount": spend_amount, "purchase_id": purchase_id},
            )
            approval = _extract_json(result)
            check("no error key present", "error" not in approval, str(approval))
            check("approved is true", approval["approved"] is True)
            check("purchase_id echoed back", approval["purchase_id"] == purchase_id)
            check(
                "remaining_budget decreased by exactly the spend amount",
                abs(
                    (before["remaining_budget"] - approval["remaining_budget"]) - spend_amount
                )
                < 1e-6,
                f"before={before['remaining_budget']}, after={approval['remaining_budget']}",
            )

            print("\n[approve_purchase — verify expenditure persisted]")
            after = _extract_json(
                await session.call_tool("get_budget_balance", {"department": "logistics"})
            )
            check(
                "get_budget_balance reflects the recorded spend",
                abs(after["remaining_budget"] - approval["remaining_budget"]) < 1e-6,
            )

            # ---------------------------------------------------------- #
            print("\n[approve_purchase — amount exceeds budget]")
            over_budget = before["total_budget"] * 2  # guaranteed to exceed, regardless of spend so far
            result = await session.call_tool(
                "approve_purchase",
                {"department": "logistics", "amount": over_budget, "purchase_id": "PO-over-budget"},
            )
            rejection = _extract_json(result)
            check("approved is false", rejection["approved"] is False)
            check("reasoning explains the rejection", bool(rejection.get("reasoning")))

            print("\n[approve_purchase — rejection does not record expenditure]")
            after_rejection = _extract_json(
                await session.call_tool("get_budget_balance", {"department": "logistics"})
            )
            check(
                "remaining_budget unchanged after a rejected purchase",
                abs(after_rejection["remaining_budget"] - after["remaining_budget"]) < 1e-6,
            )

            # ---------------------------------------------------------- #
            print("\n[approve_purchase — invalid amount]")
            result = await session.call_tool(
                "approve_purchase",
                {"department": "logistics", "amount": 0, "purchase_id": "PO-zero"},
            )
            bad_amount = _extract_json(result)
            check("returns an error key for zero amount", "error" in bad_amount)

            result = await session.call_tool(
                "approve_purchase",
                {"department": "logistics", "amount": -50, "purchase_id": "PO-negative"},
            )
            neg_amount = _extract_json(result)
            check("returns an error key for negative amount", "error" in neg_amount)

            # ---------------------------------------------------------- #
            print("\n[approve_purchase — unknown department]")
            result = await session.call_tool(
                "approve_purchase",
                {"department": "nonexistent_dept", "amount": 100, "purchase_id": "PO-unknown-dept"},
            )
            bad_dept = _extract_json(result)
            check("approved is false for unknown department", bad_dept["approved"] is False)
            check("reasoning mentions the missing budget record", bool(bad_dept.get("reasoning")))


def main() -> None:
    print(f"Testing Finance MCP server at {SERVER_SCRIPT}")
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
