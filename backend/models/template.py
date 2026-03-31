"""
Template and clause data models.
Represents the confirmation template library and ISDA clause repository.

TASK-ID: TCS-MODEL-002
"""
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ─── Enums ────────────────────────────────────────────────────────

class ClauseType(str, Enum):
    """Categories of legal clauses in trade confirmations."""
    PAYMENT = "payment"
    TERMINATION = "termination"
    DEFAULT_EVENT = "default_event"
    COLLATERAL = "collateral"
    REGULATORY = "regulatory"
    LEGAL = "legal"
    REPRESENTATION = "representation"
    DISCLOSURE = "disclosure"
    NETTING = "netting"
    FORCE_MAJEURE = "force_majeure"


class ApprovalStatus(str, Enum):
    """Clause approval status."""
    APPROVED = "approved"
    PENDING_REVIEW = "pending_review"
    DEPRECATED = "deprecated"


# ─── Clause Model ────────────────────────────────────────────────

class Clause(BaseModel):
    """
    A discrete legal clause that can be assembled into a confirmation.
    Sourced from ISDA definitions, master agreements, or custom libraries.
    """
    id: Optional[str] = Field(None, description="Database UUID")
    text: str = Field(..., description="Full clause text")
    clause_type: ClauseType = Field(..., description="Clause category")
    title: str = Field(default="", description="Short clause title")
    jurisdiction: Optional[str] = Field(None, description="Applicable jurisdiction")
    version: int = Field(default=1, description="Clause version number")
    approval_status: ApprovalStatus = Field(default=ApprovalStatus.APPROVED)
    source: str = Field(default="ISDA", description="Source: ISDA | custom | regulatory")
    regulation_ref: Optional[str] = Field(None, description="Regulation this clause satisfies")
    created_at: Optional[str] = None


class ClauseCreate(BaseModel):
    """Input model for creating a new clause."""
    text: str
    clause_type: ClauseType
    title: str = ""
    jurisdiction: Optional[str] = None
    source: str = "ISDA"
    regulation_ref: Optional[str] = None


# ─── Template Model ──────────────────────────────────────────────

class Template(BaseModel):
    """
    A confirmation template — a pre-assembled collection of clauses
    for a specific product type, jurisdiction, and counterparty.
    """
    id: Optional[str] = Field(None, description="Database UUID")
    name: str = Field(..., description="Template display name")
    product_type: str = Field(..., description="Product type this template covers")
    jurisdiction: str = Field(..., description="Jurisdiction this template is designed for")
    counterparty: Optional[str] = Field(None, description="Specific counterparty if customized")
    content: str = Field(..., description="Full template content with placeholders")
    clause_ids: list[str] = Field(default_factory=list, description="IDs of clauses used")
    version: int = Field(default=1)
    created_at: Optional[str] = None


class TemplateCreate(BaseModel):
    """Input model for creating a new template."""
    name: str
    product_type: str
    jurisdiction: str
    counterparty: Optional[str] = None
    content: str
    clause_ids: list[str] = Field(default_factory=list)


class RankedTemplate(BaseModel):
    """Template with retrieval relevance scores."""
    template: Template
    graph_score: float = Field(default=0.0, description="Score from relationship matching")
    vector_score: float = Field(default=0.0, description="Score from vector similarity")
    combined_score: float = Field(default=0.0, description="Merged ranking score")
    match_reasons: list[str] = Field(default_factory=list, description="Why this template matched")
