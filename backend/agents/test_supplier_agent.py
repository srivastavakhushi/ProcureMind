"""
test_supplier_agent.py — Independent test for the Supplier Intelligence Agent.

"Independent" here means two things:
    1. This test exercises ONLY supplier_agent.py — no other agent in the
       system is imported or involved.
    2. It drives the agent through a real ADK Runner + session, sending
       actual user messages and letting the LlmAgents genuinely call the
       MCPToolset (which spawns the real supplier_mcp.py subprocess), so a
       pass here means the whole path — prompt -> tool calls -> MCP server
       -> SQLite -> tool result -> ranking -> structured JSON — is proven
       end to end, not mocked.

Requirements to run this file:
    - `pip install google-adk mcp pydantic`
    - A configured Gemini credential, e.g. `export GOOGLE_API_KEY=...`
      (or ADC / Vertex AI env vars — anything google-genai accepts).
    - Outbound network access to the model API.

Run:
    python test_supplier_agent.py
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
for path in (str(PROJECT_ROOT), str(Path(__file__).resolve().parent)):
    if path not in sys.path:
        sys.path.insert(0, path)

PASS = "\u2713"
FAIL = "\u2717"
SKIP = "\u2013"
_failures: list[str] = []
_skipped = False


def check(label: str, condition: bool, detail: str = "") -> None:
    status = PASS if condition else FAIL
    print(f"  [{status}] {label}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        _failures.append(label)


def check_static_no_sqlite_access() -> None:
    """
    Guardrail test: prove, by reading the agent's own source, that it never
    imports sqlite3 or db.py directly. This is a structural check, not just
    a behavioral one — the agent should be INCAPABLE of bypassing MCP, not
    merely well-behaved in the one test run we happened to try.
    """
    print("\n[static check — no direct SQLite access]")
    source = Path(__file__).resolve().parent.joinpath("supplier_agent.py").read_text()
    check("does not import sqlite3", "import sqlite3" not in source)
    check("does not import db module directly", "import db" not in source)
    check("does use MCPToolset for data access", "MCPToolset" in source)


async def run_llm_backed_tests() -> None:
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    import supplier_agent
    from backend.agents.schemas import SupplierComparisonResult

    runner = InMemoryRunner(agent=supplier_agent.root_agent, app_name="procuremind-test")

    async def ask(user_text: str, user_id: str):
        session = await runner.session_service.create_session(
            app_name="procuremind-test", user_id=user_id
        )
        tool_calls_seen: set[str] = set()
        final_text = None
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=user_text)]),
        ):
            for call in event.get_function_calls():
                tool_calls_seen.add(call.name)
            if event.is_final_response() and event.content and event.content.parts:
                part_text = event.content.parts[0].text
                if part_text:
                    final_text = part_text
        return final_text, tool_calls_seen

    # ------------------------------------------------------------------ #
    print("\n[scenario 1 — category comparison with a quantity]")
    final_text, tool_calls = await ask(
        "Compare suppliers in the electronics category for an order of "
        "1000 units. Rank them and explain your reasoning.",
        user_id="test-user-1",
    )
    check("produced a final response", final_text is not None)

    check(
        "used the MCP list_suppliers tool",
        "list_suppliers" in tool_calls,
        f"tools called: {tool_calls}",
    )
    check(
        "used the MCP get_supplier_pricing tool",
        "get_supplier_pricing" in tool_calls,
        f"tools called: {tool_calls}",
    )
    check(
        "used the MCP get_supplier_history tool",
        "get_supplier_history" in tool_calls,
        f"tools called: {tool_calls}",
    )

    result = None
    if final_text:
        try:
            result = SupplierComparisonResult.model_validate_json(final_text)
        except Exception as exc:  # noqa: BLE001
            check("final response is valid structured JSON", False, str(exc))
    if result is not None:
        check("final response is valid structured JSON", True)
        check("at least one supplier evaluated", result.suppliers_evaluated >= 1)
        check(
            "ranked_suppliers is non-empty",
            len(result.ranked_suppliers) >= 1,
        )
        ranks = [s.rank for s in result.ranked_suppliers]
        check("ranks start at 1 and are unique", sorted(ranks) == list(range(1, len(ranks) + 1)))
        scores = [s.overall_score for s in result.ranked_suppliers]
        check(
            "scores are non-increasing as rank worsens (best-first ordering)",
            all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1)),
            str(scores),
        )
        check(
            "every ranked supplier has non-empty reasoning",
            all(s.reasoning.strip() for s in result.ranked_suppliers),
        )
        check("methodology field is populated", bool(result.methodology.strip()))
        check("recommendation field is populated", bool(result.recommendation.strip()))
        # Sanity: the suppliers in the result should plausibly be electronics
        # suppliers (id/name came straight from the MCP call, not invented).
        print(
            f"      -> {len(result.ranked_suppliers)} suppliers ranked; "
            f"top pick: {result.ranked_suppliers[0].supplier_name} "
            f"(score {result.ranked_suppliers[0].overall_score})"
        )

    # ------------------------------------------------------------------ #
    print("\n[scenario 2 — different priority (cheapest) changes the ranking rationale]")
    final_text_2, tool_calls_2 = await ask(
        "Among the raw_materials suppliers, which is cheapest? Compare and "
        "rank them optimizing for lowest price, and explain your reasoning.",
        user_id="test-user-2",
    )
    check("produced a final response", final_text_2 is not None)
    result_2 = None
    if final_text_2:
        try:
            result_2 = SupplierComparisonResult.model_validate_json(final_text_2)
        except Exception as exc:  # noqa: BLE001
            check("scenario 2 response is valid structured JSON", False, str(exc))
    if result_2 is not None:
        check("scenario 2 response is valid structured JSON", True)
        check(
            "scenario 2 top pick has the lowest (or near-lowest) unit price in the set",
            result_2.ranked_suppliers[0].unit_price
            == min(s.unit_price for s in result_2.ranked_suppliers),
        )

    # ------------------------------------------------------------------ #
    print("\n[scenario 3 — unknown/nonexistent category is handled gracefully]")
    final_text_3, _ = await ask(
        "Compare suppliers in the 'unobtainium' category and rank them.",
        user_id="test-user-3",
    )
    check("produced a final response even for an empty category", final_text_3 is not None)
    if final_text_3:
        try:
            result_3 = SupplierComparisonResult.model_validate_json(final_text_3)
            check(
                "empty category yields zero ranked suppliers, not fabricated ones",
                result_3.suppliers_evaluated == 0 and result_3.ranked_suppliers == [],
            )
        except Exception as exc:  # noqa: BLE001
            check("scenario 3 response is valid structured JSON", False, str(exc))


def main() -> None:
    global _skipped
    check_static_no_sqlite_access()

    missing_deps = []
    for mod in ("google.adk", "mcp", "pydantic"):
        try:
            __import__(mod)
        except ImportError:
            missing_deps.append(mod)

    has_credentials = any(
        os.environ.get(var)
        for var in ("GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_GENAI_USE_VERTEXAI")
    )

    if missing_deps or not has_credentials:
        _skipped = True
        print("\n[skip] LLM-backed scenarios not run:")
        if missing_deps:
            print(f"   [{SKIP}] missing packages: {', '.join(missing_deps)}")
        if not has_credentials:
            print(
                f"   [{SKIP}] no Gemini credentials found "
                "(set GOOGLE_API_KEY or Vertex AI env vars)"
            )
        print(
            "   Install deps + set credentials, then re-run to exercise the "
            "live agent -> MCP -> SQLite path."
        )
    else:
        asyncio.run(run_llm_backed_tests())

    print("\n" + "=" * 60)
    if _failures:
        print(f"{FAIL} {len(_failures)} check(s) failed:")
        for f in _failures:
            print(f"   - {f}")
        sys.exit(1)
    elif _skipped:
        print(f"{PASS} Static checks passed. LLM-backed checks skipped (see above).")
    else:
        print(f"{PASS} All checks passed.")


if __name__ == "__main__":
    main()
