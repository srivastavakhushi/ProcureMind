# ProcureMind

> An Enterprise Multi-Agent Procurement Platform built using **Google ADK, MCP, FastAPI, React, Gemini, and Antigravity**.

ProcureMind automates enterprise procurement by orchestrating specialized AI agents that evaluate suppliers, verify budgets, check warehouse capacity, and assess supply-chain risk before generating a single procurement recommendation.

---

## Problem Statement

Enterprise procurement requires coordination across multiple departments before approving a purchase. Teams need to evaluate suppliers, verify budgets, confirm warehouse availability, and assess supply-chain risks—often through disconnected systems and manual workflows.

## Solution

ProcureMind replaces this process with a **multi-agent AI system** where specialized agents collaborate to make procurement decisions.

---

## Google Agentic AI Concepts

| Concept | Implementation |
|---------|----------------|
| **Google ADK** | Multi-agent orchestration using Coordinator + 4 specialist agents |
| **MCP** | Each agent communicates through its own MCP server |
| **Agent Skills** | Supplier ranking, budget verification, warehouse planning, risk assessment |
| **Antigravity** | Used to build and refine the frontend dashboard |
| **Security** | Agents access data only through dedicated MCP servers |
| **Deployability** | FastAPI + React architecture, container-ready |

---

## Architecture

```text
Purchase Request
        │
        ▼
 Coordinator Agent
        │
        ▼
 Supplier Agent
        │
 ┌──────┼──────┐
 ▼      ▼      ▼
Finance Warehouse Risk
        │
        ▼
 Final Recommendation
```

---

## Tech Stack

- Google Agent Development Kit (ADK)
- Gemini
- Model Context Protocol (MCP)
- FastAPI
- React + TypeScript
- Tailwind CSS
- SQLite
- Antigravity

---

## Features

- Multi-Agent Procurement Workflow
- Supplier Ranking
- Budget Verification
- Warehouse Capacity Planning
- Supply Chain Risk Analysis
- Explainable AI Decisions
- Live Agent Orchestration Dashboard

---

## Project Structure

```text
ProcureMind/
├── backend/
│   ├── agents/
│   ├── mcp_servers/
│   ├── db.py
│   └── main.py
├── frontend/
├── .env_sample
└── README.md
```

---

## Installation

```bash
git clone https://github.com/srivastavakhushi/ProcureMind.git
cd ProcureMind

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r backend/requirements.txt

copy .env_sample .env
# Add GOOGLE_API_KEY

cd frontend
npm install
```

---

## Run

### Backend

```bash
uvicorn backend.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm run dev
```

Backend: http://localhost:8000

Swagger: http://localhost:8000/docs

Frontend: http://localhost:5173

---

## Testing

```bash
python backend/agents/test_coordinator.py

python backend/mcp_servers/test_supplier_mcp.py
python backend/mcp_servers/test_finance_mcp.py
python backend/mcp_servers/test_warehouse_mcp.py
python backend/mcp_servers/test_risk_mcp.py
```

---

## Demo

**Demo Video:** *(Add YouTube link here)*

---

Built for the **Google Agentic AI Vibe Coding Hackathon**.
