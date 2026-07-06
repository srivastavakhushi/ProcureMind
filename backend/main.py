"""
main.py — ProcureMind FastAPI server.

This is the single HTTP entrypoint that connects the React frontend to the
Google ADK multi-agent backend. It exposes:

    POST /api/procure        — kick off a full procurement workflow
    GET  /api/health         — liveness check
    GET  /api/suppliers      — list all suppliers from DB
    GET  /api/budgets/{dept} — check a department's budget
    WebSocket /ws/procure    — real-time agent status streaming

Run with:
    cd <project_root>
    python -m uvicorn backend.main:app --reload --port 8000

Or directly:
    python backend/main.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Path setup — ensure project root is importable
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

from backend.db import init_and_seed, get_all_suppliers, get_budget

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("procuremind.server")

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="ProcureMind API",
    description="Multi-agent procurement intelligence platform powered by Google ADK",
    version="1.0.0",
)

# CORS — allow the Vite dev server and common local origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Startup: ensure DB is initialized and seeded
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def startup_event():
    logger.info("Initializing database...")
    init_and_seed()
    logger.info("Database ready. ProcureMind API is live.")


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------
class ProcureRequest(BaseModel):
    """Inbound procurement request from the frontend."""
    category: str = Field(..., description="Product category, e.g. 'electronics'")
    quantity: int = Field(..., gt=0, description="Units to procure")
    department: str = Field(..., description="Budget department")
    required_date: str = Field(..., description="Required delivery date (ISO YYYY-MM-DD)")
    warehouse_name: str = Field(
        default="Central Distribution Hub",
        description="Target warehouse for receiving"
    )
    sku: str = Field(default="SKU-1001", description="SKU being procured")
    purchase_id: Optional[str] = Field(
        default=None,
        description="Optional PO / purchase identifier"
    )
    budget: Optional[float] = Field(
        default=None,
        description="Allocated budget amount from the frontend form"
    )
    priority: Optional[str] = Field(
        default="high",
        description="Priority level: low, medium, high, critical"
    )


class AgentEvent(BaseModel):
    """A single agent status update sent over WebSocket."""
    event_id: str
    timestamp: str
    agent: str
    status: str  # waiting | thinking | mcp | completed | failed
    reasoning: str = ""
    mcp_calls: list[str] = Field(default_factory=list)
    message: str = ""
    event_type: str = "info"  # info | warning | success | error
    data: Optional[dict] = None


class ProcureResponse(BaseModel):
    """Response from the synchronous /api/procure endpoint."""
    request_id: str
    status: str
    decision: Optional[dict] = None
    supplier_result: Optional[dict] = None
    finance_result: Optional[dict] = None
    warehouse_result: Optional[dict] = None
    risk_result: Optional[dict] = None
    error: Optional[str] = None
    timeline: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helper: run the full ADK coordinator workflow
# ---------------------------------------------------------------------------
async def _run_coordinator(purchase_request: dict) -> dict[str, Any]:
    """
    Run the full ProcureMind Coordinator workflow using Google ADK.
    Returns a dict with all agent results and the final decision.
    """
    try:
        from google.adk.runners import InMemoryRunner
        from google.genai import types
        from backend.agents.coordinator_agent import (
            root_agent,
            STATE_KEY_PURCHASE_REQUEST,
            STATE_KEY_SUPPLIER_RESULT,
            STATE_KEY_FINANCE_RESULT,
            STATE_KEY_WAREHOUSE_RESULT,
            STATE_KEY_RISK_RESULT,
            STATE_KEY_FINAL_DECISION,
        )
        from backend.agents.schemas import PurchaseRequest

        # Map frontend UI category and department to valid backend seed data
        cat_map = {
            "Enterprise Server Racks": "electronics",
            "Lab Centrifuges": "electronics",
            "Autonomous Delivery Drones": "electronics",
            "Cleanroom Air Filtration": "raw_materials",
            "Tactical Robotics Systems": "electronics",
        }
        dept_map = {
            "R&D Operations": "operations",
            "Global Logistics": "logistics",
            "IT Infrastructure": "engineering",
            "Facilities & Estates": "operations",
            "Security & Intelligence": "procurement",
        }

        raw_cat = purchase_request.get("category", "electronics")
        category = cat_map.get(raw_cat, raw_cat)
        if category not in ["electronics", "raw_materials", "packaging"]:
            category = "electronics"

        raw_dept = purchase_request.get("department", "procurement")
        department = dept_map.get(raw_dept, raw_dept)
        if department not in ["procurement", "engineering", "operations", "logistics"]:
            department = "procurement"

        sku = "SKU-1001"
        if category == "raw_materials":
            sku = "SKU-2001"
        elif category == "packaging":
            sku = "SKU-3001"

        # Build PurchaseRequest from the incoming dict
        pr = PurchaseRequest(
            category=category,
            quantity=purchase_request.get("quantity", 100),
            department=department,
            required_date=purchase_request.get("required_date", "2026-08-15"),
            warehouse_name=purchase_request.get("warehouse_name", "Central Distribution Hub"),
            sku=sku,
            purchase_id=purchase_request.get("purchase_id"),
        )

        runner = InMemoryRunner(agent=root_agent, app_name="procuremind")
        session = await runner.session_service.create_session(
            app_name="procuremind",
            user_id="api_user",
        )

        # Seed the purchase request into session state
        session.state[STATE_KEY_PURCHASE_REQUEST] = pr

        user_message = types.Content(
            role="user",
            parts=[types.Part(text=pr.model_dump_json())],
        )

        final_decision = None
        async for event in runner.run_async(
            user_id="api_user",
            session_id=session.id,
            new_message=user_message,
        ):
            if event.output is not None:
                final_decision = event.output

        # Collect results from session state
        result = {
            "status": "completed",
            "decision": None,
            "supplier_result": None,
            "finance_result": None,
            "warehouse_result": None,
            "risk_result": None,
        }

        if final_decision is not None:
            if hasattr(final_decision, "model_dump"):
                result["decision"] = final_decision.model_dump()
            elif isinstance(final_decision, dict):
                result["decision"] = final_decision

        # Try to read specialist results from the session state
        updated_session = await runner.session_service.get_session(
            app_name="procuremind",
            user_id="api_user",
            session_id=session.id,
        )
        if updated_session and updated_session.state:
            state = updated_session.state
            for key, result_key in [
                (STATE_KEY_SUPPLIER_RESULT, "supplier_result"),
                (STATE_KEY_FINANCE_RESULT, "finance_result"),
                (STATE_KEY_WAREHOUSE_RESULT, "warehouse_result"),
                (STATE_KEY_RISK_RESULT, "risk_result"),
            ]:
                val = state.get(key)
                if val is not None:
                    if hasattr(val, "model_dump"):
                        result[result_key] = val.model_dump()
                    elif isinstance(val, dict):
                        result[result_key] = val
                    else:
                        try:
                            result[result_key] = json.loads(str(val))
                        except (json.JSONDecodeError, TypeError):
                            result[result_key] = {"raw": str(val)}

        return result

    except Exception as e:
        logger.exception("Coordinator workflow failed")
        return {
            "status": "error",
            "decision": None,
            "error": str(e),
        }


# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Liveness / readiness check."""
    return {
        "status": "healthy",
        "service": "procuremind-api",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/suppliers")
async def list_suppliers():
    """Return all suppliers from the database."""
    try:
        suppliers = get_all_suppliers()
        return {"status": "success", "data": suppliers, "count": len(suppliers)}
    except Exception as e:
        logger.exception("Failed to list suppliers")
        return {"status": "error", "error": str(e), "data": [], "count": 0}


@app.get("/api/budgets/{department}")
async def get_department_budget(department: str):
    """Return budget info for a specific department."""
    try:
        # Map frontend UI department to database value
        dept_map = {
            "R&D Operations": "operations",
            "Global Logistics": "logistics",
            "IT Infrastructure": "engineering",
            "Facilities & Estates": "operations",
            "Security & Intelligence": "procurement",
        }
        db_dept = dept_map.get(department, department)
        budget = get_budget(db_dept)
        if budget is None:
            return {"status": "not_found", "error": f"No budget found for '{department}' (mapped to '{db_dept}')"}
        return {"status": "success", "data": budget}
    except Exception as e:
        logger.exception("Failed to get budget")
        return {"status": "error", "error": str(e)}


class SimulateDelayRequest(BaseModel):
    supplier_name: str
    event_type: str = "port_congestion"
    description: str = "Logistics exception: Port strike delay affects shipping routes."
    delay_days: int = 15


@app.post("/api/simulate-delay")
async def api_simulate_delay(request: SimulateDelayRequest):
    """
    Simulate a supplier delay by adding an active delay event in the database.
    """
    try:
        from backend.db import get_supplier_by_name, simulate_supplier_delay
        
        # Look up supplier by name (e.g. from what the agent returned, like "EuroTech Parts")
        supplier = get_supplier_by_name(request.supplier_name)
        if supplier is None:
            # Try a fuzzy lookup or fallback
            from backend.db import get_all_suppliers
            suppliers = get_all_suppliers()
            if not suppliers:
                return {"status": "error", "error": "No suppliers found in database."}
            # Look for supplier that matches part of the name
            for s in suppliers:
                if request.supplier_name.lower() in s["name"].lower() or s["name"].lower() in request.supplier_name.lower():
                    supplier = s
                    break
            if supplier is None:
                # Default fallback to first supplier
                supplier = suppliers[0]
        
        res = simulate_supplier_delay(
            supplier_id=supplier["id"],
            event_type=request.event_type,
            description=request.description,
            delay_days=request.delay_days
        )
        logger.info("Injected simulated delay for supplier %s (ID %s)", supplier["name"], supplier["id"])
        return {"status": "success", "data": res, "supplier_name": supplier["name"]}
    except Exception as e:
        logger.exception("Failed to simulate delay")
        return {"status": "error", "error": str(e)}


@app.post("/api/reset")
async def api_reset():
    """
    Reset the database by wiping it and re-seeding the initial mock data.
    This resolves/removes any simulated delays.
    """
    try:
        from backend.db import init_and_seed
        init_and_seed(force_reseed=True)
        logger.info("Database successfully reset and re-seeded.")
        return {"status": "success", "message": "Database reset and re-seeded successfully."}
    except Exception as e:
        logger.exception("Failed to reset database")
        return {"status": "error", "error": str(e)}


@app.post("/api/procure", response_model=ProcureResponse)
async def run_procurement(request: ProcureRequest):
    """
    Execute a full procurement workflow synchronously.

    This kicks off the Coordinator → Supplier → (Finance | Warehouse | Risk)
    pipeline and returns the final merged decision.
    """
    request_id = f"PR-{uuid.uuid4().hex[:8].upper()}"
    logger.info("Procurement request %s: %s", request_id, request.model_dump_json())

    # Build the purchase request dict for the coordinator
    purchase_dict = {
        "category": request.category,
        "quantity": request.quantity,
        "department": request.department,
        "required_date": request.required_date,
        "warehouse_name": request.warehouse_name,
        "sku": request.sku,
        "purchase_id": request.purchase_id or request_id,
    }

    result = await _run_coordinator(purchase_dict)

    timeline = [
        {
            "id": "1",
            "timestamp": datetime.utcnow().isoformat(),
            "agent": "system",
            "message": f"Procurement request {request_id} {'completed' if result['status'] == 'completed' else 'failed'}",
            "type": "success" if result["status"] == "completed" else "error",
        }
    ]

    return ProcureResponse(
        request_id=request_id,
        status=result.get("status", "error"),
        decision=result.get("decision"),
        supplier_result=result.get("supplier_result"),
        finance_result=result.get("finance_result"),
        warehouse_result=result.get("warehouse_result"),
        risk_result=result.get("risk_result"),
        error=result.get("error"),
        timeline=timeline,
    )


# ---------------------------------------------------------------------------
# WebSocket: real-time agent status streaming
# ---------------------------------------------------------------------------
@app.websocket("/ws/procure")
async def websocket_procurement(ws: WebSocket):
    """
    WebSocket endpoint for real-time procurement workflow updates.

    The frontend sends a JSON purchase request, and the server streams
    AgentEvent messages back as the workflow progresses.
    """
    await ws.accept()
    logger.info("WebSocket client connected")

    try:
        # Wait for the purchase request from the client
        raw = await ws.receive_text()
        request_data = json.loads(raw)
        request_id = f"PR-{uuid.uuid4().hex[:8].upper()}"

        # Helper to send events
        async def send_event(
            agent: str,
            status: str,
            reasoning: str = "",
            mcp_calls: list[str] | None = None,
            message: str = "",
            event_type: str = "info",
            data: dict | None = None,
        ):
            event = AgentEvent(
                event_id=uuid.uuid4().hex[:8],
                timestamp=datetime.utcnow().isoformat(),
                agent=agent,
                status=status,
                reasoning=reasoning,
                mcp_calls=mcp_calls or [],
                message=message,
                event_type=event_type,
                data=data,
            )
            await ws.send_text(event.model_dump_json())

        # --- Stream workflow progress ---
        await send_event(
            agent="system",
            status="thinking",
            message=f"Procurement request {request_id} received. Initializing workflow...",
            event_type="info",
        )

        await send_event(
            agent="coordinator",
            status="thinking",
            reasoning=f"Parsing purchase request: {request_data.get('category', 'unknown')} "
                      f"(Qty: {request_data.get('quantity', 0)}). Resolving delegation constraints.",
            message="Coordinator Agent initialized",
            event_type="info",
        )

        # Run the actual coordinator workflow
        purchase_dict = {
            "category": request_data.get("category", "electronics"),
            "quantity": request_data.get("quantity", 100),
            "department": request_data.get("department", "procurement"),
            "required_date": request_data.get("required_date", "2026-08-15"),
            "warehouse_name": request_data.get("warehouse_name", "Central Distribution Hub"),
            "sku": request_data.get("sku", "SKU-1001"),
            "purchase_id": request_data.get("purchase_id") or request_id,
        }

        await send_event(
            agent="supplier",
            status="thinking",
            reasoning="Starting supplier evaluation via MCP tools...",
            message="Supplier Agent triggered",
            event_type="info",
        )

        result = await _run_coordinator(purchase_dict)

        # Send supplier result
        if result.get("supplier_result"):
            await send_event(
                agent="supplier",
                status="completed",
                reasoning="Supplier evaluation complete.",
                message="Supplier Agent finished",
                event_type="success",
                data=result["supplier_result"],
            )

        # Send finance result
        if result.get("finance_result"):
            await send_event(
                agent="finance",
                status="completed",
                reasoning="Budget validation complete.",
                message="Finance Agent finished",
                event_type="success",
                data=result["finance_result"],
            )

        # Send warehouse result
        if result.get("warehouse_result"):
            await send_event(
                agent="warehouse",
                status="completed",
                reasoning="Warehouse capacity check complete.",
                message="Warehouse Agent finished",
                event_type="success",
                data=result["warehouse_result"],
            )

        # Send risk result
        if result.get("risk_result"):
            await send_event(
                agent="risk",
                status="completed",
                reasoning="Risk assessment complete.",
                message="Risk Agent finished",
                event_type="success",
                data=result["risk_result"],
            )

        # Send final decision
        await send_event(
            agent="coordinator",
            status="completed" if result["status"] == "completed" else "failed",
            reasoning=result.get("decision", {}).get("reasoning", "Workflow finished.") if result.get("decision") else "Workflow finished.",
            message="Final decision synthesized",
            event_type="success" if result["status"] == "completed" else "error",
            data={
                "request_id": request_id,
                "decision": result.get("decision"),
                "supplier_result": result.get("supplier_result"),
                "finance_result": result.get("finance_result"),
                "warehouse_result": result.get("warehouse_result"),
                "risk_result": result.get("risk_result"),
            },
        )

        # Send completion marker
        await send_event(
            agent="system",
            status="completed",
            message=f"Procurement workflow {request_id} completed",
            event_type="success",
            data={"request_id": request_id, "final": True},
        )

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.exception("WebSocket error")
        try:
            await ws.send_text(json.dumps({
                "event_id": "error",
                "timestamp": datetime.utcnow().isoformat(),
                "agent": "system",
                "status": "failed",
                "reasoning": str(e),
                "message": f"Workflow error: {e}",
                "event_type": "error",
            }))
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Direct run: `python backend/main.py`
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
