"""
Warehouse Agent — Google ADK Implementation
============================================

Responsibilities
-----------------
1. Check warehouse capacity                (skill: check_capacity)
2. Verify receiving dock availability       (skill: check_capacity)
3. Reserve a storage location + dock slot   (skill: reserve_storage)

Hard constraints
-----------------
- This agent must NEVER touch SQLite (or any relational DB) directly.
  Every fact about capacity/docks/slots comes ONLY from the Warehouse MCP
  server, through the two whitelisted MCP tools: get_capacity(), reserve_slot().
- No `import sqlite3` (or any DB driver) appears anywhere in this file —
  that is intentional and enforced by design, not just convention.

ADK design notes
-----------------
ADK does not allow an LlmAgent to both call tools *and* have a strict
`output_schema` enforced in a single step (setting output_schema disables
function-calling for that agent). So we use the standard two-stage pattern:

  [warehouse_worker_agent]  -- has the MCP-backed tools, does the real work,
                               writes its findings into session state.
        |
        v  (SequentialAgent hands off via shared session state)
        |
  [warehouse_formatter_agent] -- no tools, output_schema enforced, turns the
                                  worker's findings into the exact contract
                                  JSON the rest of the pipeline expects.

Both are wrapped in a SequentialAgent called `warehouse_agent`, which is the
single object the rest of the multi-agent system should import and run.
"""

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from google.genai import types

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool, ToolContext

# MCPToolset / StdioServerParameters give us a managed connection to an
# external MCP server process (the Warehouse MCP server) and let us restrict
# exactly which tools are exposed to the agent.
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset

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

from mcp import StdioServerParameters

logger = logging.getLogger("warehouse_agent")


# ---------------------------------------------------------------------------
# 1. Warehouse MCP connection (ONLY data source allowed for this agent)
# ---------------------------------------------------------------------------

WAREHOUSE_MCP_SCRIPT = (
    Path(__file__).resolve().parent.parent / "mcp_servers" / "warehouse_mcp.py"
)

WAREHOUSE_MCP_PARAMS = StdioConnectionParams(
    server_params=StdioServerParameters(
        command=sys.executable,
        args=[str(WAREHOUSE_MCP_SCRIPT)],
    ),
    timeout=15,
)

# `tool_filter` is a defense-in-depth measure: even if the Warehouse MCP
# server exposes additional tools later, this agent will only ever see
# get_capacity() and reserve_slot(), per the spec.
_mcp_toolset: Optional[MCPToolset] = None


async def _get_mcp_toolset() -> MCPToolset:
    """Lazily initializes a single shared connection to Warehouse MCP."""
    global _mcp_toolset
    if _mcp_toolset is None:
        _mcp_toolset = MCPToolset(
            connection_params=WAREHOUSE_MCP_PARAMS,
            tool_filter=["get_capacity", "reserve_slot"],
        )
    return _mcp_toolset


async def _call_mcp_tool(tool_name: str, **kwargs) -> Dict[str, Any]:
    """Thin, explicit wrapper around MCP tool invocation.

    Keeping this as a single choke point makes the "no SQLite / MCP only"
    constraint easy to audit: every piece of warehouse data flows through
    this one function.
    """
    toolset = await _get_mcp_toolset()
    tools = await toolset.get_tools()
    tool = next((t for t in tools if t.name == tool_name), None)
    if tool is None:
        raise RuntimeError(
            f"Warehouse MCP tool '{tool_name}' is unavailable — refusing to "
            f"fall back to any local/DB data source."
        )
    return await tool.run_async(args=kwargs, tool_context=None)


# ---------------------------------------------------------------------------
# 2. Agent Skills (the two skills named in the spec)
# ---------------------------------------------------------------------------

async def check_capacity(
    warehouse_name: str, slot_date: str, tool_context: ToolContext
) -> Dict[str, Any]:
    """Skill 1: check_capacity()

    Checks overall warehouse storage capacity AND receiving dock availability
    by calling the Warehouse MCP `get_capacity` tool. Caches the result in
    session state so `reserve_storage()` can validate against it before
    committing a reservation.
    """
    capacity_info = await _call_mcp_tool(
        "get_capacity", warehouse_name=warehouse_name, slot_date=slot_date
    )

    storage_available = bool(capacity_info.get("available_capacity", 0) > 0)
    dock_available = bool(capacity_info.get("dock_available", False))
    suggested_dock = capacity_info.get("available_dock")

    result = {
        "warehouse_name": warehouse_name,
        "slot_date": slot_date,
        "storage_available": storage_available,
        "dock_available": dock_available,
        "suggested_dock": suggested_dock,
    }

    # Persist so the reserve_storage skill (and the formatter stage) can see it.
    tool_context.state["warehouse:capacity_check"] = result
    return result


async def reserve_storage(
    warehouse_name: str,
    slot_date: str,
    sku: str,
    quantity: int,
    tool_context: ToolContext,
) -> Dict[str, Any]:
    """Skill 2: reserve_storage()

    Reserves a storage location and receiving dock slot via the Warehouse MCP
    `reserve_slot` tool. Refuses to reserve unless a prior check_capacity()
    call in this session confirmed availability — this prevents the agent
    from reserving blind.
    """
    prior_check = tool_context.state.get("warehouse:capacity_check")
    if not prior_check or not prior_check.get("storage_available") or not prior_check.get("dock_available"):
        return {
            "reserved": False,
            "receiving_slot": None,
            "reason": "check_capacity() did not confirm storage/dock availability.",
        }

    reservation = await _call_mcp_tool(
        "reserve_slot",
        warehouse_name=warehouse_name,
        slot_date=slot_date,
        sku=sku,
        quantity=quantity,
    )

    result = {
        "reserved": bool(reservation.get("success", False)),
        "receiving_slot": reservation.get("dock"),
    }
    tool_context.state["warehouse:reservation"] = result
    return result


check_capacity_tool = FunctionTool(func=check_capacity)
reserve_storage_tool = FunctionTool(func=reserve_storage)


# ---------------------------------------------------------------------------
# 3. Stage 1 — Worker agent: does the real work via MCP tools only
# ---------------------------------------------------------------------------

WORKER_INSTRUCTION = """
You are the working half of the Warehouse Agent in a supply-chain pipeline.

You will be given a "Supplier Recommendation" describing a supplier, SKU,
and quantity that an upstream agent recommends purchasing.

Using ONLY your two tools:
  1. check_capacity(warehouse_name, slot_date) — ALWAYS call this first.
  2. reserve_storage(warehouse_name, slot_date, sku, quantity) — call this ONLY if
     check_capacity() reported storage_available=true AND dock_available=true.

Never guess at capacity or dock data yourself — it must come from the tools.
If reservation is not possible, do not call reserve_storage(); just explain why.

When you are done, write a short plain-text summary of what you found and
did (capacity result, dock result, whether a reservation was made and which
dock/slot was used). Do not attempt to format final JSON yourself — a
downstream step handles that.
"""

warehouse_worker_agent = LlmAgent(
    name="warehouse_worker_agent",
    model="gemini-2.0-flash",
    description="Calls Warehouse MCP tools to check capacity/dock availability and reserve storage.",
    instruction=WORKER_INSTRUCTION,
    tools=[check_capacity_tool, reserve_storage_tool],
    # Store the worker's free-text findings in session state for the
    # formatter stage to consume.
    output_key="warehouse_worker_summary",
)


# ---------------------------------------------------------------------------
# 4. Stage 2 — Formatter agent: enforces the exact output contract
# ---------------------------------------------------------------------------

class WarehouseData(BaseModel):
    storage_available: bool
    receiving_slot: str


class WarehouseAgentOutput(BaseModel):
    agent: str = Field(default="Warehouse Agent")
    status: str  # "success" | "failed"
    reasoning: str
    data: WarehouseData


FORMATTER_INSTRUCTION = """
You will receive:
  - The original Supplier Recommendation
  - A summary of warehouse-check/reservation work already performed
    (state key: warehouse_worker_summary), plus raw check/reservation
    state (warehouse:capacity_check, warehouse:reservation).

Produce ONLY the final JSON object, matching this exact schema:

{
  "agent": "Warehouse Agent",
  "status": "success" | "failed",
  "reasoning": "<1-3 sentence explanation of the capacity/dock check and reservation outcome>",
  "data": {
    "storage_available": <true|false>,
    "receiving_slot": "<dock/slot name, or empty string if none>"
  }
}

Rules:
- status = "success" only if storage was available AND a reservation succeeded.
- Do not invent facts that weren't in the worker's summary or state.
- Output nothing except the JSON object.
"""

warehouse_formatter_agent = LlmAgent(
    name="warehouse_formatter_agent",
    model="gemini-2.0-flash",
    description="Formats warehouse worker findings into the strict Warehouse Agent output contract.",
    instruction=FORMATTER_INSTRUCTION,
    output_schema=WarehouseAgentOutput,  # no tools allowed alongside this
    output_key="warehouse_result",
)


# ---------------------------------------------------------------------------
# 5. Compose: the public `warehouse_agent` object other agents/pipelines use
# ---------------------------------------------------------------------------

warehouse_agent = SequentialAgent(
    name="warehouse_agent",
    description=(
        "Warehouse Agent: checks capacity/dock availability and reserves a "
        "storage slot, exclusively via Warehouse MCP (no SQLite/DB access)."
    ),
    sub_agents=[warehouse_worker_agent, warehouse_formatter_agent],
)


# ---------------------------------------------------------------------------
# 6. Example runner — wiring a Supplier Recommendation in and JSON out
# ---------------------------------------------------------------------------

async def run_warehouse_agent(supplier_recommendation: Dict[str, Any]) -> Dict[str, Any]:
    """Runs the Warehouse Agent pipeline for a given Supplier Recommendation
    and returns the final parsed JSON dict matching the required contract.
    """
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="warehouse_pipeline",
        user_id="pipeline",
    )

    runner = Runner(
        agent=warehouse_agent,
        app_name="warehouse_pipeline",
        session_service=session_service,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=json.dumps({"supplier_recommendation": supplier_recommendation}))],
    )

    final_text = None
    async for event in runner.run_async(
        user_id="pipeline",
        session_id=session.id,
        new_message=user_message,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_text = event.content.parts[0].text

    if final_text is None:
        # Fail closed — never fabricate a "success" result.
        return {
            "agent": "Warehouse Agent",
            "status": "failed",
            "reasoning": "No response produced by warehouse_agent pipeline.",
            "data": {"storage_available": False, "receiving_slot": ""},
        }

    return json.loads(final_text)


if __name__ == "__main__":
    from datetime import date, timedelta

    sample_supplier_recommendation = {
        "supplier": "Acme Supplies Co.",
        "sku": "SKU-10293",
        "quantity": 500,
        "warehouse_name": "Central Distribution Hub",
        "slot_date": (date.today() + timedelta(days=7)).isoformat(),
    }

    result = asyncio.run(run_warehouse_agent(sample_supplier_recommendation))
    print(json.dumps(result, indent=2))
