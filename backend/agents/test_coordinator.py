"""
test_coordinator.py

Demonstrates running the ProcureMind Coordinator end to end against a
sample PurchaseRequest.

Requires a configured model credential in your environment, e.g.:
    export GOOGLE_API_KEY=...
or Vertex AI Application Default Credentials.

Run with:
    python test_coordinator.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from google.adk.runners import InMemoryRunner
from google.genai import types

from backend.agents.coordinator_agent import STATE_KEY_PURCHASE_REQUEST, root_agent
from backend.agents.schemas import PurchaseRequest

SAMPLE_REQUEST = PurchaseRequest(
    category="electronics",
    quantity=500,
    department="procurement",
    required_date="2026-08-15",
    warehouse_name="Central Distribution Hub",
    sku="SKU-1001",
    purchase_id="PO-DEMO-001",
)


async def main() -> None:
    runner = InMemoryRunner(agent=root_agent, app_name="procuremind")

    session = await runner.session_service.create_session(
        app_name="procuremind",
        user_id="demo_user",
    )

    session.state[STATE_KEY_PURCHASE_REQUEST] = SAMPLE_REQUEST

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=SAMPLE_REQUEST.model_dump_json())],
    )

    final_decision = None
    async for event in runner.run_async(
        user_id="demo_user",
        session_id=session.id,
        new_message=user_message,
    ):
        if event.output is not None:
            final_decision = event.output

    print("=== ProcureMind Decision ===")
    if final_decision is not None:
        print(json.dumps(final_decision.model_dump(), indent=2))
    else:
        print("No decision produced — check specialist agent errors in session state.")


if __name__ == "__main__":
    asyncio.run(main())
