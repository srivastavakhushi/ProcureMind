"""
Risk Agent — Google ADK (v2.3) Implementation
===============================================

Responsibilities
-----------------
1. Evaluate supplier risk           (skill: assess_supplier_risk)
2. Detect shipment delays           (skill: assess_supplier_risk)
3. Recommend backup suppliers       (skill: recommend_backup_supplier)

Hard constraints
-----------------
- This agent must NEVER access SQLite (or any database) directly. No
  sqlite3 / DB driver import appears anywhere in this file, by design.
- Available MCP tools: get_delay_signals(), recommend_alternative_supplier().
- Compatible with Google ADK 2.3. The `LlmAgent` + `output_schema` +
  `SequentialAgent` APIs used below are stable across ADK 2.x; if you are
  pinned to an older/newer point release, double check the MCPToolset
  import path (`google.adk.tools.mcp_tool.mcp_toolset`), since that module
  has moved in some pre-2.x releases.

Output contract
-----------------
{
  "agent": "Risk Agent",
  "status": "success" | "warning" | "failed",
  "reasoning": "...",
  "data": {
    "risk_score": <0-10 int>,
    "supplier_delay": <true|false>,
    "backup_supplier": "<name, or empty string if none needed/found>"
  }
}

ADK design notes
-----------------
As with the Warehouse and Finance Agents, ADK does not allow a single
LlmAgent to both call tools and have `output_schema` enforced in the same
step (`output_schema` disables function-calling for that agent). So this
follows the same two-stage, MCP-only pattern:

  [risk_worker_agent]     -- holds the Risk MCP tools, evaluates supplier
                              risk / delay signals, optionally requests a
                              backup supplier recommendation, and writes
                              findings to session state.
        |
        v
  [risk_formatter_agent]  -- no tools, output_schema enforced, converts the
                              worker's findings into the exact contract
                              JSON above.

Both are wrapped in `risk_agent` (a SequentialAgent) — the single object
the rest of the multi-agent pipeline should import and run.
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
# server process (the Risk MCP server) and let us restrict exactly which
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

logger = logging.getLogger("risk_agent")


# ---------------------------------------------------------------------------
# 1. Risk MCP connection (ONLY data source allowed for this agent)
# ---------------------------------------------------------------------------

RISK_MCP_SCRIPT = (
    Path(__file__).resolve().parent.parent / "mcp_servers" / "risk_mcp.py"
)

RISK_MCP_PARAMS = StdioConnectionParams(
    server_params=StdioServerParameters(
        command=sys.executable,
        args=[str(RISK_MCP_SCRIPT)],
    ),
    timeout=15,
)

# `tool_filter` is a defense-in-depth measure: even if the Risk MCP server
# exposes additional tools later, this agent will only ever see
# get_delay_signals() and recommend_alternative_supplier(), per the spec.
_mcp_toolset: Optional[MCPToolset] = None

# Risk score threshold (0-10 scale) above which the agent recommends a
# backup supplier and reports status "warning" rather than "success".
RISK_WARNING_THRESHOLD = 6


async def _get_mcp_toolset() -> MCPToolset:
    """Lazily initializes a single shared connection to Risk MCP."""
    global _mcp_toolset
    if _mcp_toolset is None:
        _mcp_toolset = MCPToolset(
            connection_params=RISK_MCP_PARAMS,
            tool_filter=["get_delay_signals", "recommend_alternative_supplier"],
        )
    return _mcp_toolset


async def _call_mcp_tool(tool_name: str, **kwargs) -> Dict[str, Any]:
    """Single choke point for all Risk MCP calls.

    Funneling every MCP invocation through this one function makes the
    "Risk MCP only, never SQLite" constraint trivial to audit.
    """
    toolset = await _get_mcp_toolset()
    tools = await toolset.get_tools()
    tool = next((t for t in tools if t.name == tool_name), None)
    if tool is None:
        raise RuntimeError(
            f"Risk MCP tool '{tool_name}' is unavailable — refusing to fall "
            f"back to any local/DB data source."
        )
    return await tool.run_async(args=kwargs, tool_context=None)


# ---------------------------------------------------------------------------
# 2. Agent Skills
# ---------------------------------------------------------------------------

async def assess_supplier_risk(supplier_id: int, tool_context: ToolContext) -> Dict[str, Any]:
    """Skill 1: assess_supplier_risk()

    Evaluates supplier risk and detects shipment delays by calling the Risk
    MCP `get_delay_signals` tool. Computes a normalized 0-10 risk_score and
    a supplier_delay flag, and caches both in session state so
    `recommend_backup_supplier()` can decide whether a backup is warranted.
    """
    signals = await _call_mcp_tool("get_delay_signals", supplier_id=supplier_id)

    # Risk MCP is expected to return a raw delay-risk indicator; normalize
    # defensively in case of missing/partial fields rather than crashing.
    risk_score = int(signals.get("risk_score", 0))
    risk_score = max(0, min(10, risk_score))  # clamp to 0-10
    supplier_delay = bool(signals.get("delay_detected", False))
    delay_reason = signals.get("delay_reason", "")

    result = {
        "risk_score": risk_score,
        "supplier_delay": supplier_delay,
        "delay_reason": delay_reason,
        "needs_backup": risk_score >= RISK_WARNING_THRESHOLD or supplier_delay,
    }

    tool_context.state["risk:assessment"] = result
    return result


async def recommend_backup_supplier(supplier_id: int, tool_context: ToolContext) -> Dict[str, Any]:
    """Skill 2: recommend_backup_supplier()

    Recommends a backup supplier via the Risk MCP
    `recommend_alternative_supplier` tool. Only called when a prior
    assess_supplier_risk() indicated it's warranted (high risk score or a
    detected delay); otherwise short-circuits without hitting MCP again.
    """
    prior_assessment = tool_context.state.get("risk:assessment")

    if not prior_assessment or not prior_assessment.get("needs_backup"):
        result = {"backup_supplier": ""}
        tool_context.state["risk:backup"] = result
        return result

    recommendation = await _call_mcp_tool(
        "recommend_alternative_supplier", supplier_id=supplier_id
    )

    result = {"backup_supplier": recommendation.get("alternative_supplier", "")}
    tool_context.state["risk:backup"] = result
    return result


assess_supplier_risk_tool = FunctionTool(func=assess_supplier_risk)
recommend_backup_supplier_tool = FunctionTool(func=recommend_backup_supplier)


# ---------------------------------------------------------------------------
# 3. Stage 1 — Worker agent: does the real work via Risk MCP only
# ---------------------------------------------------------------------------

WORKER_INSTRUCTION = f"""
You are the working half of the Risk Agent in a supply-chain pipeline.

You will be given a supplier_id (integer, typically carried forward from the
Supplier Recommendation / Warehouse / Finance stages) and must evaluate
supplier risk and shipment-delay signals.

Using ONLY your two tools:
  1. assess_supplier_risk(supplier_id)     — ALWAYS call this first.
  2. recommend_backup_supplier(supplier_id) — ALWAYS call this second. It
     will only actually contact the Risk MCP backup-recommendation tool if
     the risk_score is >= {RISK_WARNING_THRESHOLD} or a delay was detected;
     otherwise it safely returns an empty backup_supplier.

Never guess at risk scores, delay signals, or backup suppliers yourself —
every value must come from the tools.

When you are done, write a short plain-text summary of what you found:
risk_score, whether a delay was detected (and why, if given), and the
backup supplier recommendation (if any). Do not attempt to format final
JSON yourself — a downstream step handles that.
"""

risk_worker_agent = LlmAgent(
    name="risk_worker_agent",
    model="gemini-2.0-flash",
    description="Calls Risk MCP tools to assess supplier risk, detect delays, and recommend backups.",
    instruction=WORKER_INSTRUCTION,
    tools=[assess_supplier_risk_tool, recommend_backup_supplier_tool],
    # Store the worker's free-text findings in session state for the
    # formatter stage to consume.
    output_key="risk_worker_summary",
)


# ---------------------------------------------------------------------------
# 4. Stage 2 — Formatter agent: enforces the exact output contract
# ---------------------------------------------------------------------------

class RiskData(BaseModel):
    risk_score: int
    supplier_delay: bool
    backup_supplier: str


class RiskAgentOutput(BaseModel):
    agent: str = Field(default="Risk Agent")
    status: str  # "success" | "warning" | "failed"
    reasoning: str
    data: RiskData


FORMATTER_INSTRUCTION = f"""
You will receive:
  - The original supplier_id / context
  - A summary of risk-assessment work already performed
    (state key: risk_worker_summary), plus raw state
    (risk:assessment, risk:backup).

Produce ONLY the final JSON object, matching this exact schema:

{{
  "agent": "Risk Agent",
  "status": "success" | "warning" | "failed",
  "reasoning": "<1-3 sentence explanation of the risk/delay findings and any backup recommendation>",
  "data": {{
    "risk_score": <integer 0-10>,
    "supplier_delay": <true|false>,
    "backup_supplier": "<name, or empty string if none>"
  }}
}}

Rules:
- status = "warning" if risk_score >= {RISK_WARNING_THRESHOLD} or supplier_delay is true.
- status = "success" if risk is low and no delay was detected.
- status = "failed" only if the underlying tools could not produce a result.
- Do not invent facts that weren't in the worker's summary or state.
- Output nothing except the JSON object.
"""

risk_formatter_agent = LlmAgent(
    name="risk_formatter_agent",
    model="gemini-2.0-flash",
    description="Formats risk worker findings into the strict Risk Agent output contract.",
    instruction=FORMATTER_INSTRUCTION,
    output_schema=RiskAgentOutput,  # no tools allowed alongside this
    output_key="risk_result",
)


# ---------------------------------------------------------------------------
# 5. Compose: the public `risk_agent` object other agents/pipelines use
# ---------------------------------------------------------------------------

risk_agent = SequentialAgent(
    name="risk_agent",
    description=(
        "Risk Agent: evaluates supplier risk, detects shipment delays, and "
        "recommends backup suppliers, exclusively via Risk MCP (no SQLite)."
    ),
    sub_agents=[risk_worker_agent, risk_formatter_agent],
)


# ---------------------------------------------------------------------------
# 6. Example runner — wiring a supplier context in and structured JSON out
# ---------------------------------------------------------------------------

async def run_risk_agent(context: Dict[str, Any]) -> Dict[str, Any]:
    """Runs the Risk Agent pipeline for a given supplier context and returns
    the final parsed JSON dict matching the required contract.
    """
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="risk_pipeline",
        user_id="pipeline",
    )

    runner = Runner(
        agent=risk_agent,
        app_name="risk_pipeline",
        session_service=session_service,
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=json.dumps({"context": context}))],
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
        # Fail closed — never fabricate a "success"/"warning" result.
        return {
            "agent": "Risk Agent",
            "status": "failed",
            "reasoning": "No response produced by risk_agent pipeline.",
            "data": {"risk_score": 0, "supplier_delay": False, "backup_supplier": ""},
        }

    return json.loads(final_text)


if __name__ == "__main__":
    sample_context = {
        "supplier_id": 1,
    }

    result = asyncio.run(run_risk_agent(sample_context))
    print(json.dumps(result, indent=2))
