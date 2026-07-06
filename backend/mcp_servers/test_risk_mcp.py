"""
test_risk_mcp.py — Integration test for the Risk MCP server.

This does NOT call the Python functions in risk_mcp.py directly.
It spawns risk_mcp.py as a real subprocess and talks to it over the
actual MCP protocol (stdio transport), exactly the way ADK's MCPToolset
will. That's the only way to be confident the server is genuinely
MCP-compliant rather than just "a module with matching function names."

Run:
    python test_risk_mcp.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_SCRIPT = Path(__file__).resolve().parent / "risk_mcp.py"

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
                "both tools are registered, and only those two",
                tool_names == {"get_delay_signals", "recommend_alternative_supplier"},
                f"got {tool_names}",
            )

            # We need supplier ids/names to test against. The Risk MCP
            # doesn't expose a listing tool itself (by design — that's the
            # Supplier MCP's job), so pull the seeded roster straight from
            # the shared data layer to find suppliers by name, exactly like
            # test_supplier_mcp.py does via list_suppliers().
            sys.path.insert(0, str(SERVER_SCRIPT.resolve().parent.parent))
            import db  # noqa: E402

            db.init_and_seed()
            all_suppliers = db.get_all_suppliers()
            shenzhen = next(s for s in all_suppliers if s["name"] == "Shenzhen Fast Supply")
            pacific_rim = next(s for s in all_suppliers if s["name"] == "Pacific Rim Supply Co")
            eurotech = next(s for s in all_suppliers if s["name"] == "EuroTech Parts")

            # ---------------------------------------------------------- #
            print("\n[get_delay_signals — supplier with an active delay event]")
            result = await session.call_tool("get_delay_signals", {"supplier_id": shenzhen["id"]})
            signals = _extract_json(result)
            check("no error key present", "error" not in signals, str(signals))
            check("delay_detected is true", signals["delay_detected"] is True)
            check(
                "risk_score is an int between 0 and 10",
                isinstance(signals["risk_score"], int) and 0 <= signals["risk_score"] <= 10,
                str(signals.get("risk_score")),
            )
            check(
                "delay_reason mentions the active event",
                "congestion" in signals["delay_reason"].lower(),
                signals["delay_reason"],
            )
            check("active_events is a non-empty list", isinstance(signals["active_events"], list)
                  and len(signals["active_events"]) > 0)

            print("\n[get_delay_signals — supplier with no active delay events]")
            result = await session.call_tool("get_delay_signals", {"supplier_id": eurotech["id"]})
            clean_signals = _extract_json(result)
            check("delay_detected is false", clean_signals["delay_detected"] is False)
            check("active_events is an empty list", clean_signals["active_events"] == [])
            check(
                "delay_reason indicates no active events",
                clean_signals["delay_reason"] == "No active delay events reported.",
            )
            check(
                "risk_score is low for a highly reliable, delay-free supplier",
                clean_signals["risk_score"] <= 2,
                str(clean_signals["risk_score"]),
            )

            print("\n[get_delay_signals — invalid supplier id]")
            result = await session.call_tool("get_delay_signals", {"supplier_id": 999999})
            bad_signals = _extract_json(result)
            check("returns an error key for unknown supplier", "error" in bad_signals)

            # ---------------------------------------------------------- #
            print("\n[recommend_alternative_supplier — at-risk supplier]")
            result = await session.call_tool(
                "recommend_alternative_supplier", {"supplier_id": shenzhen["id"]}
            )
            recommendation = _extract_json(result)
            check("no error key present", "error" not in recommendation, str(recommendation))
            check(
                "alternative is a different supplier in the same category",
                recommendation["alternative_supplier"] != shenzhen["name"],
            )
            same_category_names = {
                s["name"] for s in all_suppliers if s["category"] == shenzhen["category"]
            }
            check(
                "alternative belongs to the same category roster",
                recommendation["alternative_supplier"] in same_category_names,
            )
            check("reason is a non-empty string", isinstance(recommendation["reason"], str)
                  and len(recommendation["reason"]) > 0)
            check(
                "reason references the original supplier",
                shenzhen["name"] in recommendation["reason"],
                recommendation["reason"],
            )

            print("\n[recommend_alternative_supplier — another at-risk supplier]")
            result = await session.call_tool(
                "recommend_alternative_supplier", {"supplier_id": pacific_rim["id"]}
            )
            recommendation2 = _extract_json(result)
            check("no error key present", "error" not in recommendation2, str(recommendation2))
            check(
                "alternative is not the original supplier itself",
                recommendation2["alternative_supplier"] != pacific_rim["name"],
            )

            print("\n[recommend_alternative_supplier — invalid supplier id]")
            result = await session.call_tool(
                "recommend_alternative_supplier", {"supplier_id": 999999}
            )
            bad_recommendation = _extract_json(result)
            check("returns an error key for unknown supplier", "error" in bad_recommendation)


def main() -> None:
    print(f"Testing Risk MCP server at {SERVER_SCRIPT}")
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
