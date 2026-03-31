"""
Validation result models for the Dual Validation Engine.
Deterministic + Semantic layers with risk scoring.

TASK-ID: TCS-MODEL-003
"""
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ─── Enums ────────────────────────────────────────────────────────

class RiskLevel(str, Enum):
    """Risk severity categories."""
    LOW = "low"           # 0-20: Auto-approve
    MEDIUM = "medium"     # 21-50: Recommend review
    HIGH = "high"         # 51-80: Require review
    CRITICAL = "critical" # 81+: Block + escalate


class ValidationStatus(str, Enum):
    """Overall validation outcome."""
    PASSED = "passed"
    WARNINGS = "warnings"
    FAILED = "failed"


class CheckCategory(str, Enum):
    """What aspect the validation check covers."""
    FIELD_PRESENCE = "field_presence"
    FORMAT = "format"
    LOGIC = "logic"
    REGULATORY = "regulatory"
    SEMANTIC = "semantic"


# ─── Deterministic Validation ────────────────────────────────────

class DeterministicCheck(BaseModel):
    """Single rule-based check result."""
    rule_id: str = Field(..., description="Unique rule identifier, e.g., DET-001")
    field: str = Field(..., description="Field being checked")
    category: CheckCategory
    passed: bool
    message: str = Field(..., description="Human-readable result description")
    severity: RiskLevel = Field(default=RiskLevel.MEDIUM)


class DeterministicResult(BaseModel):
    """Aggregated deterministic validation output."""
    total_checks: int = 0
    passed_checks: int = 0
    failed_checks: int = 0
    checks: list[DeterministicCheck] = Field(default_factory=list)
    status: ValidationStatus = ValidationStatus.PASSED


# ─── Semantic Validation ─────────────────────────────────────────

class SemanticDeviation(BaseModel):
    """A detected meaning change between template and trade clause."""
    deviation_id: str = Field(..., description="Unique deviation ID, e.g., SEM-001")
    template_clause: str = Field(..., description="Original template clause text")
    trade_clause: str = Field(..., description="Trade's version of the clause")
    clause_type: str = Field(..., description="Type of clause being compared")
    similarity_score: float = Field(..., ge=0.0, le=1.0, description="Cosine similarity")
    is_deviation: bool = Field(default=False, description="Below warning threshold?")
    is_high_risk: bool = Field(default=False, description="Below critical threshold?")
    explanation: str = Field(default="", description="What changed and why it matters")


class SemanticResult(BaseModel):
    """Aggregated semantic validation output."""
    total_comparisons: int = 0
    deviations_found: int = 0
    high_risk_count: int = 0
    deviations: list[SemanticDeviation] = Field(default_factory=list)
    status: ValidationStatus = ValidationStatus.PASSED


# ─── Risk Scoring ────────────────────────────────────────────────

class RiskBreakdown(BaseModel):
    """Detailed risk score components."""
    economic_impact: int = Field(default=0, description="Points from economic term changes")
    legal_impact: int = Field(default=0, description="Points from legal clause changes")
    regulatory_impact: int = Field(default=0, description="Points from compliance gaps")
    counterparty_multiplier: float = Field(default=1.0, description="Risk multiplier for counterparty")
    raw_score: int = 0
    final_score: int = 0
    risk_level: RiskLevel = RiskLevel.LOW
    recommendation: str = ""


# ─── Combined Report ─────────────────────────────────────────────

class DeviationReport(BaseModel):
    """
    Complete dual validation output — the main deliverable of the
    validation engine. Combines deterministic checks, semantic
    analysis, and risk scoring into one report.
    """
    trade_id: str
    template_id: Optional[str] = None
    deterministic: DeterministicResult = Field(default_factory=DeterministicResult)
    semantic: SemanticResult = Field(default_factory=SemanticResult)
    risk: RiskBreakdown = Field(default_factory=RiskBreakdown)
    overall_status: ValidationStatus = ValidationStatus.PASSED
    requires_human_review: bool = False
    audit_notes: list[str] = Field(default_factory=list, description="Audit trail notes")
