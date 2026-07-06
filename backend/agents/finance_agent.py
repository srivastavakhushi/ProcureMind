"""
Finance Agent — Google ADK Implementation
==========================================

Responsibilities
-----------------
1. Verify procurement budget         (skill: budget_check)
2. Approve or reject the purchase    (skill: approve_purchase)
3. Explain financial reasoning       (both skills contribute to `reasoning`)

Hard constraints
-----------------
- This agent must ONLY talk to Finance MCP. No direct database access of any
  kind (SQLite or otherwise) is used or imported anywhere in this file.
- Available MCP tools: get_budget_balance(), approve_purchase().

Output contract
-----------------
{
  "approved": <true|false>,
  "remaining_budget": <number>,
  "reasoning": "<explanation>"
}

ADK design notes
-----------------
Same production pattern as the Warehouse Agent: an LlmAgent cannot reliably
both call tools *and* have a strict `output_schema` enforced in the same
step (setting output_schema turns off function-calling for that agent). So
we split into two stages, chained with a SequentialAgent:

  [finance_worker_agent]    -- holds the Finance MCP tools, does the real
                                budget check + approval decision, writes
                                findings into session state.
        |
        v
  [finance_formatter_agent] -- no tools, output_schema enforced, converts
                                the worker's findings into the exact
                                {approved, remaining_budget, reasoning}
                                contract.

Both are wrapped in `finance_agent` (a SequentialAgent), which is the single
object the rest of the multi-agent pipeline should import and run.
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

# MCPToolset / StdioServerParameters manage a connection to an external MCP
# server process (the Finance MCP server) and let us restrict exactly which
# tools are exposed to this agent.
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

logger = logging.getLogger("finance_agent")


# ---------------------------------------------------------------------------
# 1. Finance MCP connection (ONLY data source allowed for this agent)
# ---------------------------------------------------------------------------

FINANCE_MCP_SCRIPT = (
    Path(__file__).resolve().parent.parent / "mcp_servers" / "finance_mcp.py"
)

FINANCE_MCP_PARAMS = StdioConnectionParams(
    server_params=StdioServerParameters(
        command=sys.executable,
        args=[str(FINANCE_MCP_SCRIPT)],
    ),
    timeout=15,
)

# `tool_filter` is a defense-in-depth measure: even if the Finance MCP server
# exposes additional tools later, this agent will only ever see
# get_budget_balance() and approve_purchase(), per the spec.
_mcp_toolset: Optional[MCPToolset] = None


async def _get_mcp_toolset() -> MCPToolset:
    """Lazily initializes a single shared connection to Finance MCP."""
    global _mcp_toolset
    if _mcp_toolset is None:
        _mcp_toolset = MCPToolset(
            connection_params=FINANCE_MCP_PARAMS,
            tool_filter=["get_budget_balance", "approve_purchase"],
        )
    return _mcp_toolset


async def _call_mcp_tool(tool_name: str, **kwargs) -> Dict[str, Any]:
    """Single choke point for all Finance MCP calls.

    Keeping every MCP invocation funneled through this one function makes
    the "Finance MCP only, no direct DB access" constraint trivial to audit.
    """
    toolset = await _get_mcp_toolset()
    tools = await toolset.get_tools()
    tool = next((t for t in tools if t.name == tool_name), None)
    if tool is None:
        raise RuntimeError(
            f"Finance MCP tool '{tool_name}' is unavailable — refusing to "
            f"fall back to any local/DB data source."
        )
    return await tool.run_async(args=kwargs, tool_context=None)


# ---------------------------------------------------------------------------
# 2. Agent Skills
# ---------------------------------------------------------------------------

async def budget_check(department: str, amount: float, tool_context: ToolContext) -> Dict[str, Any]:
    """Skill 1: budget_check()

    Verifies procurement budget by calling the Finance MCP `get_budget_balance`
    tool, and determines whether the requested `amount` fits within the
    remaining balance. Caches the result in session state so
    `approve_purchase()` can validate against it before approving.
    """
    balance_info = await _call_mcp_tool("get_budget_balance", department=department)

    remaining_budget = float(balance_info.get("remaining_budget", 0.0))
    within_budget = amount <= remaining_budget

    result = {
        "remaining_budget": remaining_budget,
        "requested_amount": amount,
        "within_budget": within_budget,
    }

    # Persist so the approve_purchase skill (and the formatter stage) can see it.
    tool_context.state["finance:budget_check"] = result
    return result


async def approve_purchase(
    department: str,
    amount: float,
    purchase_id: str,
    tool_context: ToolContext,
) -> Dict[str, Any]:
    """Skill 2: approve_purchase()

    Approves or rejects the purchase via the Finance MCP `approve_purchase`
    tool. Refuses to call MCP approval unless a prior budget_check() in this
    session confirmed the amount is within budget — a purchase is never
    rubber-stamped without a verified budget check first.
    """
    prior_check = tool_context.state.get("finance:budget_check")

    if not prior_check:
        return {
            "approved": False,
            "remaining_budget": None,
            "reasoning": "No prior budget_check() found; refusing to approve blind.",
        }

    if not prior_check.get("within_budget"):
        return {
            "approved": False,
            "remaining_budget": prior_check.get("remaining_budget"),
            "reasoning": (
                f"Requested amount {prior_check.get('requested_amount')} exceeds "
                f"remaining budget {prior_check.get('remaining_budget')}."
            ),
        }

    approval = await _call_mcp_tool(
        "approve_purchase",
        department=department,
        amount=amount,
        purchase_id=purchase_id,
    )

    result = {
        "approved": bool(approval.get("approved", False)),
        "remaining_budget": float(
            approval.get("remaining_budget", prior_check.get("remaining_budget"))
        ),
        "reasoning": approval.get(
            "reasoning",
            f"Purchase {purchase_id} approved within available budget.",
        ),
    }
    tool_context.state["finance:approval"] = result
    return result


budget_check_tool = FunctionTool(func=budget_check)
approve_purchase_tool = FunctionTool(func=approve_purchase)


# ---------------------------------------------------------------------------
# 3. Stage 1 — Worker agent: does the real work via Finance MCP only
# ---------------------------------------------------------------------------

WORKER_INSTRUCTION = """
You are the working half of the Finance Agent in a procurement pipeline.

You will be given a purchase request (department, amount, purchase_id,
typically derived from an upstream Supplier Recommendation / Warehouse Agent
result) and must decide whether to approve it.

Using ONLY your two tools:
  1. budget_check(department, amount)   — ALWAYS call this first.
  2. approve_purchase(department, amount, purchase_id) — call this next,
     regardless of whether budget_check found the amount within budget;
     it will safely reject if the budget doesn't allow it.

Never guess at budget figures yourself — every number must come from the
tools. Do not call approve_purchase() before budget_check() in the same turn.

When you are done, write a short plain-text summary of what you found and
decided (remaining budget, whether it was within budget, and whether the
purchase was approved, plus the reasoning returned by the tools). Do not
attempt to format final JSON yourself — a downstream step handles that.
"""

finance_worker_agent = LlmAgent(
    name="finance_worker_agent",
    model="gemini-2.0-flash",
    description="Calls Finance MCP tools to verify budget and approve/reject a purchase.",
    instruction=WORKER_INSTRUCTION,
    tools=[budget_check_tool, approve_purchase_tool],
    # Store the worker's free-text findings in session state for the
    # formatter stage to consume.
    output_key="finance_worker_summary",
)


# ---------------------------------------------------------------------------
# 4. Stage 2 — Formatter agent: enforces the exact output contract
# ---------------------------------------------------------------------------

class FinanceAgentOutput(BaseModel):
    approved: bool
    remaining_budget: float
    reasoning: str = Field(
        ...,
        description="Financial reasoning behind the approval/rejection decision.",
    )


FORMATTER_INSTRUCTION = """
You will receive:
  - The original purchase request
  - A summary of finance-check/approval work already performed
    (state key: finance_worker_summary), plus raw check/approval state
    (finance:budget_check, finance:approval).

Produce ONLY the final JSON object, matching this exact schema:

{
  "approved": <true|false>,
  "remaining_budget": <number>,
  "reasoning": "<clear explanation of the budget check and approval decision>"
}

Rules:
- approved must exactly reflect the outcome of approve_purchase() (or, if it
  was never called because the budget check failed, approved = false).
- remaining_budget must be the numeric value returned by the tools — never
  invented.
- reasoning should be concise (1-3 sentences) and state the financial basis
  for the decision (e.g. amount vs. remaining budget).
- Output nothing except the JSON object.
"""

finance_formatter_agent = LlmAgent(
    name="finance_formatter_agent",
    model="gemini-2.0-flash",
    description="Formats finance worker findings into the strict Finance Agent output contract.",
    instruction=FORMATTER_INSTRUCTION,
    output_schema=FinanceAgentOutput,  # no tools allowed alongside this
    output_key="finance_result",
)


# ---------------------------------------------------------------------------
# 5. Compose: the public `finance_agent` object other agents/pipelines use
# ---------------------------------------------------------------------------

finance_agent = SequentialAgent(
    name="finance_agent",
    description=(
        "Finance Agent: verifies procurement budget and approves/rejects a "
        "purchase, exclusively via Finance MCP (no direct DB access)."
    ),
    sub_agents=[finance_worker_agent, finance_formatter_agent],
)


# ---------------------------------------------------------------------------
# 6. Example runner — wiring a purchase request in and JSON out
# ---------------------------------------------------------------------------

async def run_finance_agent(purchase_request: Dict[str, Any]) -> Dict[str, Any]:
    """Runs the Finance Agent pipeline for a given purchase request and
    returns the final parsed JSON dict matching {approved, remaining_budget,
    reasoning}.
    """
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="finance_pipeline",
        user_id="pipeline",
    )

    runner = Runner(
        agent=finance_agent,
        app_name="finance_pipeline",
        session_service=session_service,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=json.dumps({"purchase_request": purchase_request}))],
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
        # Fail closed — never fabricate an "approved" result.
        return {
            "approved": False,
            "remaining_budget": 0.0,
            "reasoning": "No response produced by finance_agent pipeline.",
        }

    return json.loads(final_text)


if __name__ == "__main__":
    sample_purchase_request = {
        "department": "procurement",
        "amount": 12500.00,
        "purchase_id": "PO-88213",
    }

    result = asyncio.run(run_finance_agent(sample_purchase_request))
    print(json.dumps(result, indent=2))
