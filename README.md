# ProcureMind

> An Enterprise Multi-Agent Procurement Decision Platform built with Google Agent Development Kit (ADK), Model Context Protocol (MCP), FastAPI, React, and Gemini.

ProcureMind automates enterprise procurement by orchestrating specialized AI agents that evaluate suppliers, verify budgets, check warehouse capacity, and assess supply-chain risk before generating a single explainable procurement recommendation.

---

## Problem Statement

Enterprise procurement is a collaborative process involving multiple departments.

Before a purchase can be approved, organizations typically need to answer questions such as:

- Which supplier offers the best balance of cost, quality, and reliability?
- Does the requesting department have sufficient budget?
- Can the warehouse receive and store the shipment?
- Are there any supply-chain disruptions or supplier risks?

Today, these decisions often require manual coordination across multiple systems, resulting in slow approvals, inconsistent decisions, and operational delays.

---

## Our Solution

ProcureMind replaces manual coordination with an autonomous multi-agent procurement system.

Instead of relying on a single LLM, specialized AI agents collaborate to independently evaluate procurement decisions before producing one unified recommendation.

Each agent has a clearly defined responsibility and communicates exclusively through Model Context Protocol (MCP) servers.

---

## Google Agentic AI Concepts Demonstrated

| Concept | Implementation |
|----------|----------------|
| Google ADK Multi-Agent System | Coordinator orchestrates Supplier, Finance, Warehouse and Risk Agents |
| Model Context Protocol (MCP) | Every specialist agent communicates through its own MCP server |
| Agent Skills | Supplier comparison, budget verification, warehouse reservation, risk assessment and backup supplier recommendation |
| Antigravity | Used to rapidly prototype and refine the enterprise frontend dashboard |
| Security | MCP tool allow-lists restrict each agent to only the tools required for its responsibilities |
| Deployability | FastAPI backend + React frontend designed for Docker / Google Cloud Run deployment |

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
             ┌────────────────┼────────────────┐
             ▼                ▼                ▼
      Finance Agent    Warehouse Agent    Risk Agent
             │                │                │
             └────────────────┼────────────────┘
                              ▼
               Final Procurement Decision
