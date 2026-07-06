"""
schemas.py — Shared structured output contracts for ProcureMind agents.

Supplier schemas and coordinator schemas live here so the test suite, API
layer, and downstream consumers can import them without dragging in ADK /
MCP / LLM dependencies.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SupplierScore(BaseModel):
    """One supplier's place in the ranking, with the evidence behind it."""

    supplier_id: int = Field(..., description="The supplier's numeric id.")
    supplier_name: str = Field(..., description="The supplier's display name.")
    rank: int = Field(
        ..., ge=1, description="1 = best overall choice, increasing = worse."
    )
    overall_score: float = Field(
        ..., ge=0, le=100, description="Composite score on a 0-100 scale."
    )

    # Raw facts the score was built from — pulled from MCP tool results,
    # never invented by the model. Kept alongside the score so a human (or
    # downstream system) can audit the ranking without re-querying.
    unit_price: float = Field(..., description="Unit price used in the comparison.")
    lead_time_days: int = Field(..., description="Lead time in days.")
    quality_rating: float = Field(..., ge=0, le=5, description="Quality rating (0-5).")
    reliability_score: float = Field(
        ..., ge=0, le=1, description="Reliability score (0-1)."
    )
    active_delay_events: int = Field(
        default=0, ge=0, description="Count of currently active delay events."
    )
    estimated_total_cost: Optional[float] = Field(
        default=None,
        description="unit_price * quantity, if a quantity was specified.",
    )

    strengths: list[str] = Field(
        default_factory=list, description="Short bullet points in this supplier's favor."
    )
    concerns: list[str] = Field(
        default_factory=list, description="Short bullet points working against this supplier."
    )
    reasoning: str = Field(
        ..., description="1-3 sentence explanation of why this supplier landed at this rank."
    )


class SupplierComparisonResult(BaseModel):
    """Top-level structured response returned by the Supplier Intelligence Agent."""

    category: Optional[str] = Field(
        default=None, description="Category filter used for the comparison, if any."
    )
    quantity_considered: Optional[int] = Field(
        default=None, description="Order quantity used to price suppliers, if any."
    )
    suppliers_evaluated: int = Field(
        ..., ge=0, description="Number of suppliers included in the comparison."
    )
    ranked_suppliers: list[SupplierScore] = Field(
        ..., description="Suppliers ordered best (rank 1) to worst."
    )
    methodology: str = Field(
        ...,
        description="How the score was computed — which factors and weights were used.",
    )
    recommendation: str = Field(
        ..., description="Final plain-language recommendation and top-line justification."
    )


class PurchaseRequest(BaseModel):
    """Inbound procurement request consumed by the Coordinator workflow."""

    category: str = Field(..., description="Supplier category, e.g. electronics.")
    quantity: int = Field(..., gt=0, description="Units to procure.")
    department: str = Field(
        ...,
        description="Budget department charged for the spend (matches Finance MCP).",
    )
    required_date: str = Field(
        ..., description="Required delivery/receiving date (ISO YYYY-MM-DD)."
    )
    warehouse_name: str = Field(
        default="Central Distribution Hub",
        description="Target warehouse for receiving (matches Warehouse MCP).",
    )
    sku: str = Field(default="SKU-1001", description="SKU being procured.")
    purchase_id: Optional[str] = Field(
        default=None,
        description="Optional PO / purchase identifier for Finance approval.",
    )


class SpecialistError(BaseModel):
    """Recorded when a specialist agent fails or returns no result."""

    agent: str
    error: str


class ProcurementDecision(BaseModel):
    """Final merged decision produced by the Coordinator synthesis step."""

    supplier: Optional[str] = None
    finance_status: Optional[str] = None
    warehouse_status: Optional[str] = None
    risk_status: Optional[str] = None
    overall_status: str
    reasoning: str
    recommendation: str
    errors: list[SpecialistError] = Field(default_factory=list)
