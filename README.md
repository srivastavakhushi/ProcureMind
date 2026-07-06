# ProcureMind

ProcureMind is a multi-agent procurement platform. You submit a purchase request, and a pipeline of AI agents evaluates suppliers, checks budget, confirms warehouse capacity, and assesses supply-chain risk — then returns a single merged decision.

Agents are built with **Google ADK 2.3**. They never query the database directly; each specialist talks to its own **MCP server**, which reads from a shared SQLite database.

```
Purchase Request → Coordinator → Supplier Agent
                                      ↓
                         Finance │ Warehouse │ Risk  (parallel)
                                      ↓
                              Final Decision
```

---

## What each agent does

### Coordinator Agent
The orchestrator. It does not call MCP tools or touch the database.

1. Receives a `PurchaseRequest`
2. Runs the **Supplier Agent** first to pick a supplier
3. Fans out to **Finance**, **Warehouse**, and **Risk** agents in parallel
4. Waits for all three to finish
5. Merges their outputs into one `ProcurementDecision`

Conflict rules it applies:
- Finance rejected → overall status **rejected**
- No warehouse capacity → recommend delayed delivery
- High risk → recommend a contingency / backup supplier

---

### Supplier Agent
Finds and ranks the best supplier for the request.

- Calls **Supplier MCP** tools: `list_suppliers`, `get_supplier_pricing`, `get_supplier_history`
- Compares candidates on price, lead time, quality, and reliability
- Scores and ranks suppliers (best = rank 1)
- Returns a structured comparison with reasoning and a recommendation

---

### Finance Agent
Decides whether the purchase fits the department budget.

- Calls **Finance MCP** tools: `get_budget_balance`, `approve_purchase`
- Checks remaining budget against the requested amount
- Approves or rejects the spend
- Returns `{ approved, remaining_budget, reasoning }`

---

### Warehouse Agent
Checks whether the order can be received and stored.

- Calls **Warehouse MCP** tools: `get_capacity`, `reserve_slot`
- Verifies storage capacity and dock availability for the target warehouse and date
- Reserves a receiving slot if capacity allows
- Returns whether storage is available and which dock was assigned

---

### Risk Agent
Evaluates supplier reliability and flags supply-chain risk.

- Calls **Risk MCP** tools: `get_delay_signals`, `recommend_alternative_supplier`
- Computes a risk score (0–10) and detects active shipment delays
- Recommends a backup supplier when risk is high or delays are detected
- Returns `{ risk_score, supplier_delay, backup_supplier }`

---

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| **Python 3.11+** | 3.13+ tested |
| **Node.js 18+** | For the React frontend |
| **Gemini API key** | Create one at [Google AI Studio](https://aistudio.google.com/apikey) |

---

## Setup

```powershell
# 1. Open the project
cd C:\Users\khush\Downloads\Procure_Mind

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install backend dependencies
pip install -r backend\requirements.txt

# 4. Configure environment variables
copy .env_sample .env
# Edit .env and set:
#   GOOGLE_API_KEY=your_key_here

# 5. Install frontend dependencies
cd frontend
npm install
cd ..
```

Optional in `.env`:

```env
SUPPLIER_AGENT_MODEL=gemini-2.0-flash   # default is gemini-2.5-flash
```

---

## Commands

### Run the full app

**Terminal 1 — Backend API** (from project root):

```powershell
python -m uvicorn backend.main:app --reload --port 8000
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

**Terminal 2 — Frontend** (from project root):

```powershell
cd frontend
npm run dev
```

- UI: http://localhost:5173

---

### Run the coordinator end-to-end

Requires `GOOGLE_API_KEY`. Runs all agents in one workflow:

```powershell
cd backend\agents
python test_coordinator.py
```

---

### Run individual agent tests

**Supplier agent** (requires API key):

```powershell
cd backend\agents
python test_supplier_agent.py
```

**Standalone supplier CLI:**

```powershell
cd backend\agents
python supplier_agent.py "Compare suppliers in the electronics category for 1000 units"
```

**Finance / Warehouse / Risk** (requires API key):

```powershell
cd backend\agents
python finance_agent.py
python warehouse_agent.py
python risk_agent.py
```

---

### Run MCP server tests

No API key needed — tests MCP servers over stdio:

```powershell
cd backend\mcp_servers
python test_supplier_mcp.py
python test_finance_mcp.py
python test_warehouse_mcp.py
python test_risk_mcp.py
```

---

### API examples

**Submit a procurement request:**

```powershell
curl -X POST http://localhost:8000/api/procure `
  -H "Content-Type: application/json" `
  -d '{"category":"electronics","quantity":500,"department":"procurement","required_date":"2026-08-15","warehouse_name":"Central Distribution Hub","sku":"SKU-1001"}'
```

**Reset database** (clears simulated delays):

```powershell
curl -X POST http://localhost:8000/api/reset
```

---

## Project structure

```
Procure_Mind/
├── backend/
│   ├── main.py                 # FastAPI server
│   ├── db.py                   # SQLite data layer
│   ├── agents/                 # ADK agents + coordinator
│   └── mcp_servers/            # MCP tool servers + tests
├── frontend/                   # React UI
├── .env                        # GOOGLE_API_KEY (local, not committed)
└── .env_sample
```

---

## Seeded data (for valid test inputs)

| Field | Valid values |
|-------|--------------|
| **Category** | `electronics`, `raw_materials`, `packaging` |
| **Department** | `procurement`, `engineering`, `operations`, `logistics` |
| **Warehouse** | `Central Distribution Hub`, `West Coast Facility` |
| **SKU** | `SKU-1001`, `SKU-2001`, `SKU-3001` |

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `429 RESOURCE_EXHAUSTED` | Gemini free-tier quota hit — wait, use a new project/key, enable billing, or set `SUPPLIER_AGENT_MODEL=gemini-2.0-flash` |
| `ImportError: backend` | Run commands from the project root with venv activated |
| MCP returns errors | Use seeded values from the table above |
