# ProcureMind

Multi-agent procurement intelligence platform built with **Google ADK 2.3**, **MCP (Model Context Protocol)**, **FastAPI**, and **React**.

A purchase request flows through a Coordinator workflow that orchestrates specialist agents. Each agent reads live data only through its MCP server — never directly from SQLite.

```
Purchase Request
       │
       ▼
┌──────────────────┐
│   Coordinator    │  (ADK Workflow — fan-out / fan-in, no MCP/DB access)
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Supplier Agent  │──► supplier_mcp.py
└────────┬─────────┘
         │  (parallel)
    ┌────┼────┐
    ▼    ▼    ▼
 Finance Warehouse Risk
 Agent   Agent  Agent
   │       │      │
   ▼       ▼      ▼
finance  warehouse risk
 _mcp     _mcp    _mcp
    \      |      /
     \     |     /
      ▼    ▼    ▼
      procuremind.db  (SQLite — shared data layer)
```

---

## Project structure

```
Procure_Mind/
├── .env                    # Local secrets (not committed)
├── .env_sample             # Template for GOOGLE_API_KEY
├── config.py               # Env validation helper
├── README.md
│
├── backend/
│   ├── main.py             # FastAPI server (REST + WebSocket)
│   ├── db.py               # SQLite schema, seed data, helpers
│   ├── procuremind.db      # Auto-created on first run
│   ├── requirements.txt
│   │
│   ├── agents/
│   │   ├── coordinator_agent.py   # ADK Workflow graph (orchestrator)
│   │   ├── supplier_agent.py      # Supplier ranking & comparison
│   │   ├── finance_agent.py       # Budget check & approval
│   │   ├── warehouse_agent.py     # Capacity & dock reservation
│   │   ├── risk_agent.py          # Delay signals & backup supplier
│   │   ├── schemas.py             # Shared Pydantic contracts
│   │   ├── test_coordinator.py    # End-to-end coordinator test
│   │   └── test_supplier_agent.py # Supplier agent E2E test
│   │
│   └── mcp_servers/
│       ├── supplier_mcp.py        # list_suppliers, get_supplier_pricing, get_supplier_history
│       ├── finance_mcp.py         # get_budget_balance, approve_purchase
│       ├── warehouse_mcp.py         # get_capacity, reserve_slot
│       ├── risk_mcp.py            # get_delay_signals, recommend_alternative_supplier
│       └── test_*.py              # MCP integration tests (stdio transport)
│
└── frontend/
    ├── src/                  # React + TypeScript + Tailwind UI
    ├── package.json
    └── vite.config.ts
```

---

## Prerequisites

| Tool | Version / notes |
|------|-----------------|
| Python | 3.11+ recommended (3.13+ tested) |
| Node.js | 18+ (for the React frontend) |
| Gemini API key | [Google AI Studio](https://aistudio.google.com/apikey) |

---

## Setup

### 1. Clone and configure environment

```powershell
cd C:\Users\khush\Downloads\Procure_Mind

# Copy env template and add your API key
copy .env_sample .env
```

Edit `.env`:

```env
GOOGLE_API_KEY=your_key_here

# Optional — supplier agent model (default: gemini-2.5-flash)
SUPPLIER_AGENT_MODEL=gemini-2.0-flash
```

> **Quota note:** The free tier limits requests per model per day. If you hit `429 RESOURCE_EXHAUSTED`, wait for reset, use a new Google Cloud project, enable billing, or switch to `gemini-2.0-flash`.

### 2. Install backend dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 3. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

---

## Running the application

### Backend API (FastAPI)

From the **project root**:

```powershell
# Option A — uvicorn directly
python -m uvicorn backend.main:app --reload --port 8000

# Option B — via main.py
python backend\main.py
```

API docs: http://localhost:8000/docs

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Liveness check |
| `/api/suppliers` | GET | List all seeded suppliers |
| `/api/budgets/{department}` | GET | Department budget balance |
| `/api/procure` | POST | Run full procurement workflow |
| `/api/simulate-delay` | POST | Inject a supplier delay event |
| `/api/reset` | POST | Wipe DB and re-seed |
| `/ws/procure` | WebSocket | Stream agent progress + final decision |

**Example procure request:**

```powershell
curl -X POST http://localhost:8000/api/procure `
  -H "Content-Type: application/json" `
  -d '{"category":"electronics","quantity":500,"department":"procurement","required_date":"2026-08-15","warehouse_name":"Central Distribution Hub","sku":"SKU-1001"}'
```

### Frontend (React + Vite)

```powershell
cd frontend
npm run dev
```

Open http://localhost:5173

Build for production:

```powershell
cd frontend
npm run build
npm run preview
```

---

## Running agents & tests

All commands assume the project root is on `PYTHONPATH` or you run from the indicated directory.

### MCP server tests (no LLM required)

These spawn each MCP server as a real subprocess over stdio:

```powershell
cd backend\mcp_servers
python test_supplier_mcp.py
python test_finance_mcp.py
python test_warehouse_mcp.py
python test_risk_mcp.py
```

### Supplier agent (requires GOOGLE_API_KEY)

```powershell
cd backend\agents
python test_supplier_agent.py
```

Standalone CLI:

```powershell
cd backend\agents
python supplier_agent.py "Compare suppliers in the electronics category for 1000 units"
```

### Full coordinator workflow (requires GOOGLE_API_KEY)

Runs Supplier → Finance + Warehouse + Risk → synthesis:

```powershell
cd backend\agents
python test_coordinator.py
```

### Run individual specialist agents

```powershell
cd backend\agents
python finance_agent.py
python warehouse_agent.py
python risk_agent.py
```

### Run MCP servers standalone (stdio)

Normally agents spawn these automatically. For debugging:

```powershell
python backend\mcp_servers\supplier_mcp.py
python backend\mcp_servers\finance_mcp.py
python backend\mcp_servers\warehouse_mcp.py
python backend\mcp_servers\risk_mcp.py
```

---

## Seeded database reference

The SQLite database (`backend/procuremind.db`) is created and seeded automatically on startup.

**Supplier categories:** `electronics`, `raw_materials`, `packaging`

**Budget departments:** `procurement`, `engineering`, `operations`, `logistics`

**Warehouses:** `Central Distribution Hub`, `West Coast Facility`

**Sample SKUs:** `SKU-1001` (electronics), `SKU-2001` (raw materials), `SKU-3001` (packaging)

Use these values in purchase requests and agent tests for reliable results.

---

## Agent architecture

| Agent | MCP tools | Output state key |
|-------|-----------|------------------|
| Supplier | `list_suppliers`, `get_supplier_pricing`, `get_supplier_history` | `supplier_result` |
| Finance | `get_budget_balance`, `approve_purchase` | `finance_result` |
| Warehouse | `get_capacity`, `reserve_slot` | `warehouse_result` |
| Risk | `get_delay_signals`, `recommend_alternative_supplier` | `risk_result` |

Each specialist agent uses a two-stage **SequentialAgent** pattern:

1. **Worker** — calls MCP tools, writes findings to session state
2. **Formatter** — produces strict JSON via `output_schema`

The **Coordinator** reads those state keys and merges them into a `ProcurementDecision` with conflict rules (e.g. finance rejected → overall rejected, high risk → recommend contingency plan).

---

## Environment variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GOOGLE_API_KEY` | Yes | — | Gemini API key for all LLM agents |
| `SUPPLIER_AGENT_MODEL` | No | `gemini-2.5-flash` | Model for supplier agent stages |

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `AttributeError: 'str' object has no attribute 'role'` | Pass `types.Content(...)` to `run_async`, not a raw string |
| `429 RESOURCE_EXHAUSTED` | Gemini quota hit — wait, new project/key, billing, or cheaper model |
| `ImportError: cannot import backend` | Run commands from project root or add root to `PYTHONPATH` |
| MCP tool returns `error` for department/warehouse | Use seeded values listed above |
| `ModuleNotFoundError: google.adk` | Activate venv and `pip install -r backend/requirements.txt` |

ADK warnings like `[EXPERIMENTAL] feature FeatureName.PLUGGABLE_AUTH is enabled` are harmless and can be ignored.

---

## Tech stack

- **Agents:** Google ADK 2.3 (`Workflow`, `SequentialAgent`, `MCPToolset`)
- **MCP:** `mcp` SDK + FastMCP (stdio transport)
- **API:** FastAPI + Uvicorn + WebSockets
- **Data:** SQLite (`backend/db.py`)
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4
- **Validation:** Pydantic 2

---

## License

See repository for license details.
