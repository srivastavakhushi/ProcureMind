"""
supplier_agent.py — Supplier Intelligence Agent (Google ADK 2.3).

Responsibilities:
    - Compare suppliers against each other on price, lead time, quality,
      and reliability.
    - Rank them best-to-worst with a transparent, reproducible scoring
      methodology.
    - Explain the reasoning behind every rank, citing the actual data
      pulled from the Supplier MCP server.
    - Return a single structured JSON object (see schemas.SupplierComparisonResult).

Data access:
    This agent NEVER touches SQLite (db.py) or the filesystem directly. Its
    only source of supplier data is the Supplier MCP server (supplier_mcp.py),
    reached exclusively through ADK's MCPToolset over the stdio transport.
    If the MCP server is unreachable, the agent has no fallback data path —
    by design, so there is no way for it to silently start guessing at
    numbers instead of calling the tool.

Design — why two sub-agents instead of one:
    ADK's `output_schema` (used to force structured JSON output) and tool use
    are mutually exclusive on the same LlmAgent: once output_schema is set,
    that agent is constrained to emit schema-conforming JSON directly and
    cannot also issue tool calls in the same turn. So this is a two-stage
    SequentialAgent pipeline:

      1. `supplier_research_agent` — has the MCPToolset, is free to call
         list_suppliers / get_supplier_pricing / get_supplier_history as many
         times as needed, and writes its findings (prose + the raw numbers)
         to session state under `supplier_research`.

      2. `supplier_ranking_agent` — has no tools at all. It reads
         `{supplier_research}` from state and is responsible only for
         scoring, ranking, and packaging everything into the final
         `SupplierComparisonResult` JSON via `output_schema`.

    Both stages run under one `root_agent`, so the caller still gets a
    single request/response and a single structured JSON result.

Run standalone:
    python supplier_agent.py "Compare suppliers for the electronics category
    for an order of 1000 units and recommend one."

Test independently (spins up its own Runner/session, no other agent needed):
    python test_supplier_agent.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv  

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

from google.adk.agents import LlmAgent, SequentialAgent
# Some environments/package versions expose the MCP session class under a
# slightly different module path. Try the known path first and fall back to
# an alternate import. If neither is available (e.g. running tests without
# the ADK installed), provide a minimal local stand-in so linting/import
# checks and basic execution that doesn't actually call MCP can proceed.
try:
    from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
except Exception:
    try:
        from google.adk.tools.mcp_tool.session_manager import StdioConnectionParams
    except Exception:
        from dataclasses import dataclass

        @dataclass
        class StdioConnectionParams:
            server_params: object
            timeout: int = 15
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset
from mcp import StdioServerParameters

from backend.agents.schemas import SupplierComparisonResult

# --------------------------------------------------------------------------- #
# MCP connection — the ONLY way this agent ever sees supplier data.
# --------------------------------------------------------------------------- #

SUPPLIER_MCP_SCRIPT = (
    Path(__file__).resolve().parent.parent / "mcp_servers" / "supplier_mcp.py"
)

MODEL_NAME = os.environ.get("SUPPLIER_AGENT_MODEL", "gemini-2.5-flash")

supplier_toolset = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[str(SUPPLIER_MCP_SCRIPT)],
        ),
        timeout=15,
    ),
    # Defensive allow-list: even if the server ever grows more tools, this
    # agent is only ever offered the three it's built around.
    tool_filter=["list_suppliers", "get_supplier_pricing", "get_supplier_history"],
)


# --------------------------------------------------------------------------- #
# Stage 1 — research: gather real data via MCP tools, no scoring yet.
# --------------------------------------------------------------------------- #

RESEARCH_INSTRUCTION = """\
You are a procurement research assistant. Your only job in this stage is to
gather accurate, complete supplier data — you do NOT produce the final
ranking or JSON here.

You have exactly three tools, all served over MCP by the Supplier MCP
server. You must use them for every fact; never estimate, recall, or invent
supplier numbers from your own knowledge.

    - list_suppliers(category=None): browse/filter the supplier catalog.
    - get_supplier_pricing(supplier_id, quantity=1): a priced quote for a
      specific quantity.
    - get_supplier_history(supplier_id): a supplier's delay/incident track
      record and reliability rollup.

Workflow for a comparison request:
    1. Call list_suppliers, filtered by category if the user mentioned one.
       If the user named specific suppliers instead of a category, call
       list_suppliers() with no filter and pick out the ones they named.
    2. For every candidate supplier from step 1, call get_supplier_pricing
       with the requested quantity (default 1 if none was given).
    3. For every candidate supplier from step 1, call get_supplier_history
       to learn its delay history and reliability/quality figures.
    4. If any tool call returns an "error" key, note it and exclude that
       supplier rather than guessing at its data.

Then write a clear, structured research summary in plain text covering,
for EVERY supplier you looked at: id, name, region, unit price, estimated
total cost (if a quantity was given), lead time, quality rating,
reliability score, count of active delay events, and count of total
recorded delay events. Include anything else notable from the delay
history (e.g. recurring issue types).

Be thorough — the next stage will rank and explain suppliers using ONLY
what you write here, and cannot call any tools itself.
"""

supplier_research_agent = LlmAgent(
    name="supplier_research_agent",
    model=MODEL_NAME,
    description=(
        "Gathers supplier pricing, lead time, quality, and reliability data "
        "via the Supplier MCP server."
    ),
    instruction=RESEARCH_INSTRUCTION,
    tools=[supplier_toolset],
    output_key="supplier_research",
)


# --------------------------------------------------------------------------- #
# Stage 2 — compare, rank, and explain, packaged as strict JSON.
# --------------------------------------------------------------------------- #

RANKING_INSTRUCTION = """\
You are a supplier ranking analyst. You have NO tools. Your only input is
the research below, gathered a moment ago from the live Supplier MCP
server — treat every number in it as ground truth, and do not introduce
any supplier, price, or figure that is not present in it.

<supplier_research>
{supplier_research}
</supplier_research>

Your job:
    1. Compare the suppliers in the research above against each other.
    2. Rank them from best (rank 1) to worst using this default weighting
       unless the user's request clearly implies different priorities
       (e.g. "cheapest option" -> weight price much higher; "most
       reliable" -> weight reliability much higher):
           - Unit price / total cost   : 30%
           - Reliability score          : 30%
           - Lead time                  : 20%
           - Quality rating             : 20%
       Active delay events should pull a supplier's rank down even if its
       raw reliability_score is decent — treat unresolved active delays as
       a live risk, not just history.
    3. Compute an overall_score on a 0-100 scale for each supplier that is
       internally consistent with the rank order (rank 1 has the highest
       score).
    4. For each supplier, write 1-3 short strengths, 0-3 concerns, and a
       concise reasoning sentence that references the actual numbers
       (e.g. "Lowest unit price ($X) and zero active delay events, but the
       longest lead time (Y days) of the group.").
    5. Write a short `methodology` string describing the weighting you
       used and why (including any deviation from the default weights).
    6. Write a `recommendation`: 1-3 sentences naming the top pick and the
       single clearest trade-off a buyer should know about.

If the research above indicates a supplier had an error and no usable
data, exclude it from ranked_suppliers entirely rather than guessing.

Return ONLY the structured JSON result — no prose outside the JSON.
"""

supplier_ranking_agent = LlmAgent(
    name="supplier_ranking_agent",
    model=MODEL_NAME,
    description=(
        "Scores, ranks, and explains suppliers from prior research, "
        "returning a single structured JSON result."
    ),
    instruction=RANKING_INSTRUCTION,
    output_schema=SupplierComparisonResult,
    output_key="supplier_result",
)


# --------------------------------------------------------------------------- #
# Public entry point — a single agent the rest of the system talks to.
# --------------------------------------------------------------------------- #

root_agent = SequentialAgent(
    name="supplier_intelligence_agent",
    description=(
        "Compares, ranks, and explains suppliers using live data from the "
        "Supplier MCP server. Never queries SQLite directly."
    ),
    sub_agents=[supplier_research_agent, supplier_ranking_agent],
)

# Alias used by the Coordinator workflow graph.
supplier_agent = root_agent


# --------------------------------------------------------------------------- #
# Standalone CLI runner: `python supplier_agent.py "<request>"`
# --------------------------------------------------------------------------- #

async def _run_cli(user_text: str) -> None:
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    runner = InMemoryRunner(agent=root_agent, app_name="procuremind")
    session = await runner.session_service.create_session(
        app_name="procuremind", user_id="cli-user"
    )

    final_text = None
    async for event in runner.run_async(
        user_id="cli-user",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=user_text)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_text = event.content.parts[0].text

    print(final_text or "(no final response produced)")


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or (
        "Compare suppliers in the electronics category for an order of "
        "1000 units and recommend one."
    )
    asyncio.run(_run_cli(query))
