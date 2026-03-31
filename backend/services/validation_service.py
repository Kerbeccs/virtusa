"""
Validation Service — Dual Validation Engine (Machine 2).

Layer 1: Deterministic — rule-based checks for field presence, format, logic, regulatory
Layer 2: Semantic — Pinecone Rerank API for real ML-based meaning comparison
Layer 3: Risk Scoring — weighted formula combining economic + legal + regulatory impact

TASK-ID: TCS-SVC-004
"""
from __future__ import annotations
import asyncio
import logging
from datetime import date
from typing import Optional
import re

from models.trade import TradeJSON
from models.template import Clause
from models.validation import (
    DeterministicCheck, DeterministicResult, SemanticDeviation,
    SemanticResult, RiskBreakdown, DeviationReport,
    RiskLevel, ValidationStatus, CheckCategory,
)
from config import load_config
from services.storage_service import get_pinecone

logger = logging.getLogger(__name__)

_config = load_config()
_val_cfg = _config["validation"]


# ═══════════════════════════════════════════════════════════════════
# LAYER 1: DETERMINISTIC VALIDATION
# ═══════════════════════════════════════════════════════════════════

def _check_field_presence(trade: TradeJSON) -> list[DeterministicCheck]:
    """Verify all required fields exist and are non-empty."""
    checks = []
    required_fields = [
        ("trade_id", trade.trade_id, "Trade ID"),
        ("notional.amount", trade.notional.amount, "Notional Amount"),
        ("notional.currency", trade.notional.currency, "Notional Currency"),
        ("dates.trade_date", trade.dates.trade_date, "Trade Date"),
        ("dates.effective_date", trade.dates.effective_date, "Effective Date"),
        ("dates.maturity_date", trade.dates.maturity_date, "Maturity Date"),
        ("product_type", trade.product_type, "Product Type"),
        ("parties", trade.parties, "Counterparties"),
    ]

    for i, (field, value, label) in enumerate(required_fields, 1):
        has_value = bool(value) and (not isinstance(value, list) or len(value) >= 2)
        checks.append(DeterministicCheck(
            rule_id=f"DET-FP-{i:03d}",
            field=field,
            category=CheckCategory.FIELD_PRESENCE,
            passed=has_value,
            message=f"{label} {'present' if has_value else 'MISSING or invalid'}",
            severity=RiskLevel.HIGH if not has_value else RiskLevel.LOW,
        ))

    return checks


def _check_format(trade: TradeJSON) -> list[DeterministicCheck]:
    """Validate field formats (currency codes, date formats, etc.)."""
    checks = []

    # Currency — must be 3-letter ISO
    is_valid_ccy = bool(re.match(r'^[A-Z]{3}$', trade.notional.currency))
    checks.append(DeterministicCheck(
        rule_id="DET-FMT-001",
        field="notional.currency",
        category=CheckCategory.FORMAT,
        passed=is_valid_ccy,
        message=f"Currency '{trade.notional.currency}' {'is valid ISO 4217' if is_valid_ccy else 'is NOT valid ISO 4217 (must be 3 uppercase letters)'}",
        severity=RiskLevel.HIGH if not is_valid_ccy else RiskLevel.LOW,
    ))

    # Notional — must be positive
    is_positive = trade.notional.amount > 0
    checks.append(DeterministicCheck(
        rule_id="DET-FMT-002",
        field="notional.amount",
        category=CheckCategory.FORMAT,
        passed=is_positive,
        message=f"Notional {trade.notional.amount:,.2f} {'is positive' if is_positive else 'must be POSITIVE'}",
        severity=RiskLevel.CRITICAL if not is_positive else RiskLevel.LOW,
    ))

    # Trade ID format
    has_id = len(trade.trade_id) > 0 and trade.trade_id != "UNKNOWN"
    checks.append(DeterministicCheck(
        rule_id="DET-FMT-003",
        field="trade_id",
        category=CheckCategory.FORMAT,
        passed=has_id,
        message=f"Trade ID '{trade.trade_id}' {'is valid' if has_id else 'is missing or unknown'}",
        severity=RiskLevel.HIGH if not has_id else RiskLevel.LOW,
    ))

    return checks


def _check_logic(trade: TradeJSON) -> list[DeterministicCheck]:
    """Validate business logic (date ordering, rate ranges, etc.)."""
    checks = []

    # Maturity > Effective
    dates_ok = trade.dates.maturity_date > trade.dates.effective_date
    checks.append(DeterministicCheck(
        rule_id="DET-LOG-001",
        field="dates",
        category=CheckCategory.LOGIC,
        passed=dates_ok,
        message=f"Maturity ({trade.dates.maturity_date}) {'>' if dates_ok else '<='} Effective ({trade.dates.effective_date})" +
                ("" if dates_ok else " — maturity must be AFTER effective date"),
        severity=RiskLevel.CRITICAL if not dates_ok else RiskLevel.LOW,
    ))

    # Effective >= Trade Date
    eff_ok = trade.dates.effective_date >= trade.dates.trade_date
    checks.append(DeterministicCheck(
        rule_id="DET-LOG-002",
        field="dates",
        category=CheckCategory.LOGIC,
        passed=eff_ok,
        message=f"Effective date ({trade.dates.effective_date}) {'≥' if eff_ok else '<'} Trade date ({trade.dates.trade_date})" +
                ("" if eff_ok else " — effective date should not be before trade date"),
        severity=RiskLevel.MEDIUM if not eff_ok else RiskLevel.LOW,
    ))

    # Fixed rate range (if present)
    if trade.fixed_leg:
        rate = trade.fixed_leg.fixed_rate
        rate_ok = 0 < rate < 0.50  # Between 0% and 50%
        checks.append(DeterministicCheck(
            rule_id="DET-LOG-003",
            field="fixed_leg.fixed_rate",
            category=CheckCategory.LOGIC,
            passed=rate_ok,
            message=f"Fixed rate {rate*100:.2f}% {'is within' if rate_ok else 'is OUTSIDE'} expected range (0-50%)",
            severity=RiskLevel.HIGH if not rate_ok else RiskLevel.LOW,
        ))

    return checks


def _check_regulatory(trade: TradeJSON, available_clauses: list[str] = None) -> list[DeterministicCheck]:
    """Check jurisdiction-specific regulatory requirements."""
    checks = []
    jurisdiction = trade.legal.governing_law
    clause_texts = available_clauses or []

    # Map jurisdiction to required regulations
    jurisdiction_reqs = {
        "English Law": [("EMIR", "EMIR")],
        "UK": [("EMIR", "EMIR")],
        "EU": [("EMIR", "EMIR"), ("MiFID II", "MiFID")],
        "New York Law": [("Dodd-Frank", "Dodd-Frank")],
        "US": [("Dodd-Frank", "Dodd-Frank")],
    }

    required = jurisdiction_reqs.get(jurisdiction, [])

    for reg_name, keyword in required:
        found = any(keyword.lower() in c.lower() for c in clause_texts) if clause_texts else False
        checks.append(DeterministicCheck(
            rule_id=f"DET-REG-{reg_name.replace(' ', '').replace('-', '')[:6].upper()}",
            field="regulatory_clauses",
            category=CheckCategory.REGULATORY,
            passed=found,
            message=f"{reg_name} clause {'found' if found else 'MISSING'} for {jurisdiction} jurisdiction",
            severity=RiskLevel.HIGH if not found else RiskLevel.LOW,
        ))

    return checks


def run_deterministic_validation(
    trade: TradeJSON,
    clause_texts: list[str] = None,
) -> DeterministicResult:
    """
    Run all deterministic validation rules against a trade.

    Returns:
        DeterministicResult with individual check details
    """
    all_checks = []
    all_checks.extend(_check_field_presence(trade))
    all_checks.extend(_check_format(trade))
    all_checks.extend(_check_logic(trade))
    all_checks.extend(_check_regulatory(trade, clause_texts))

    passed = sum(1 for c in all_checks if c.passed)
    failed = len(all_checks) - passed

    status = ValidationStatus.PASSED
    if failed > 0:
        has_critical = any(c.severity == RiskLevel.CRITICAL and not c.passed for c in all_checks)
        status = ValidationStatus.FAILED if has_critical else ValidationStatus.WARNINGS

    return DeterministicResult(
        total_checks=len(all_checks),
        passed_checks=passed,
        failed_checks=failed,
        checks=all_checks,
        status=status,
    )


# ═══════════════════════════════════════════════════════════════════
# LAYER 2: SEMANTIC VALIDATION (Pinecone Rerank API)
# ═══════════════════════════════════════════════════════════════════

def _basic_similarity(text_a: str, text_b: str) -> float:
    """
    Fallback word-overlap similarity (Jaccard).
    Used only when Pinecone reranking is unavailable.
    """
    words_a = set(text_a.lower().split())
    words_b = set(text_b.lower().split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union)


async def _rerank_similarity(query_text: str, document_text: str) -> float:
    """
    Compute semantic similarity using Pinecone Rerank API.
    Returns a 0-1 score where 1.0 = identical meaning.
    """
    pc = get_pinecone()
    try:
        results = await pc.rerank_documents(
            query=query_text,
            documents=[document_text],
            top_n=1,
        )
        if results and len(results) > 0:
            return results[0].get("score", 0.0)
    except Exception as e:
        logger.warning(f"Rerank failed, falling back to basic similarity: {e}")
    # Fallback
    return _basic_similarity(query_text, document_text)


async def run_semantic_validation(
    template_clauses: list[dict],
    trade_clauses: list[dict],
) -> SemanticResult:
    """
    Compare template clauses against trade clauses for meaning changes.

    Uses Pinecone Rerank API (bge-reranker-v2-m3) for real ML-based
    semantic similarity scoring. Falls back to Jaccard if API unavailable.

    Args:
        template_clauses: List of {"type": str, "text": str} from template
        trade_clauses: List of {"type": str, "text": str} from trade/modified

    Returns:
        SemanticResult with deviation details
    """
    deviations: list[SemanticDeviation] = []
    warn_threshold = _val_cfg.semantic_similarity_warning
    crit_threshold = _val_cfg.semantic_similarity_critical

    # Match by clause type
    trade_by_type = {c["type"]: c["text"] for c in trade_clauses}

    for i, tc in enumerate(template_clauses, 1):
        tc_type = tc.get("type", "")
        tc_text = tc.get("text", "")
        trade_text = trade_by_type.get(tc_type, "")

        if not trade_text:
            continue

        # Use Pinecone Rerank API for real semantic similarity
        similarity = await _rerank_similarity(tc_text, trade_text)

        is_deviation = similarity < warn_threshold
        is_high_risk = similarity < crit_threshold

        explanation = ""
        if is_high_risk:
            explanation = f"SIGNIFICANT wording change detected in {tc_type} clause. Similarity {similarity:.1%} is below critical threshold {crit_threshold:.1%}. Legal meaning may have changed."
        elif is_deviation:
            explanation = f"Minor wording variation in {tc_type} clause. Similarity {similarity:.1%} is below warning threshold {warn_threshold:.1%}."

        deviations.append(SemanticDeviation(
            deviation_id=f"SEM-{i:03d}",
            template_clause=tc_text[:200],
            trade_clause=trade_text[:200],
            clause_type=tc_type,
            similarity_score=round(similarity, 4),
            is_deviation=is_deviation,
            is_high_risk=is_high_risk,
            explanation=explanation,
        ))

    deviation_count = sum(1 for d in deviations if d.is_deviation)
    high_risk_count = sum(1 for d in deviations if d.is_high_risk)

    status = ValidationStatus.PASSED
    if high_risk_count > 0:
        status = ValidationStatus.FAILED
    elif deviation_count > 0:
        status = ValidationStatus.WARNINGS

    return SemanticResult(
        total_comparisons=len(deviations),
        deviations_found=deviation_count,
        high_risk_count=high_risk_count,
        deviations=deviations,
        status=status,
    )


# ═══════════════════════════════════════════════════════════════════
# LAYER 3: RISK SCORING
# ═══════════════════════════════════════════════════════════════════

def calculate_risk_score(
    deterministic: DeterministicResult,
    semantic: SemanticResult,
    trade: TradeJSON,
    counterparty_risk: str = "normal",
) -> RiskBreakdown:
    """
    Calculate weighted risk score from validation results.

    Scoring Formula:
      economic_impact: based on deterministic check failures on economic fields
      legal_impact: based on semantic deviations on legal/termination clauses
      regulatory_impact: based on missing regulatory clauses
      counterparty_multiplier: high-risk counterparties get 1.5x

    Risk Levels:
      0-20: LOW → Auto-approve
      21-50: MEDIUM → Recommend review
      51-80: HIGH → Require review
      81+: CRITICAL → Block + escalate
    """
    economic = 0
    legal = 0
    regulatory = 0

    # Score from deterministic failures
    for check in deterministic.checks:
        if check.passed:
            continue

        if check.category == CheckCategory.FIELD_PRESENCE:
            economic += 15
        elif check.category == CheckCategory.FORMAT:
            economic += 10
        elif check.category == CheckCategory.LOGIC:
            economic += 25
        elif check.category == CheckCategory.REGULATORY:
            regulatory += 30

    # Score from semantic deviations
    for dev in semantic.deviations:
        if not dev.is_deviation:
            continue

        if dev.clause_type in ("termination", "default_event"):
            legal += 30
        elif dev.clause_type in ("payment", "collateral"):
            legal += 20
        elif dev.clause_type in ("regulatory",):
            regulatory += 25
        else:
            legal += 10

        if dev.is_high_risk:
            legal += 15

    # Counterparty multiplier
    multiplier = 1.5 if counterparty_risk == "high" else 1.0
    raw = economic + legal + regulatory
    final = int(raw * multiplier)

    # Determine risk level
    if final <= _val_cfg.risk_auto_approve_max:
        level = RiskLevel.LOW
        rec = "Auto-approve — no significant issues detected."
    elif final <= _val_cfg.risk_review_max:
        level = RiskLevel.MEDIUM
        rec = "Recommend review — minor deviations or missing fields detected."
    elif final <= _val_cfg.risk_require_review_max:
        level = RiskLevel.HIGH
        rec = "Require review — significant deviations or regulatory gaps found."
    else:
        level = RiskLevel.CRITICAL
        rec = "BLOCK & ESCALATE — critical issues require immediate attention."

    return RiskBreakdown(
        economic_impact=economic,
        legal_impact=legal,
        regulatory_impact=regulatory,
        counterparty_multiplier=multiplier,
        raw_score=raw,
        final_score=final,
        risk_level=level,
        recommendation=rec,
    )


# ═══════════════════════════════════════════════════════════════════
# COMBINED VALIDATION PIPELINE
# ═══════════════════════════════════════════════════════════════════

async def run_full_validation(
    trade: TradeJSON,
    template_clauses: list[dict] = None,
    trade_clauses: list[dict] = None,
    clause_texts: list[str] = None,
    counterparty_risk: str = "normal",
) -> DeviationReport:
    """
    Execute the complete dual validation pipeline.

    Args:
        trade: Standardized trade JSON
        template_clauses: Original template clauses for semantic comparison
        trade_clauses: Modified/trade-specific clauses
        clause_texts: All clause texts for regulatory checking
        counterparty_risk: "high" or "normal"

    Returns:
        DeviationReport — the complete audit-ready validation output
    """
    # Layer 1
    det_result = run_deterministic_validation(trade, clause_texts)

    # Layer 2 (async — uses Pinecone Rerank API)
    sem_result = SemanticResult()
    if template_clauses and trade_clauses:
        sem_result = await run_semantic_validation(template_clauses, trade_clauses)

    # Layer 3
    risk = calculate_risk_score(det_result, sem_result, trade, counterparty_risk)

    # Overall status
    if det_result.status == ValidationStatus.FAILED or sem_result.status == ValidationStatus.FAILED:
        overall = ValidationStatus.FAILED
    elif det_result.status == ValidationStatus.WARNINGS or sem_result.status == ValidationStatus.WARNINGS:
        overall = ValidationStatus.WARNINGS
    else:
        overall = ValidationStatus.PASSED

    return DeviationReport(
        trade_id=trade.trade_id,
        deterministic=det_result,
        semantic=sem_result,
        risk=risk,
        overall_status=overall,
        requires_human_review=risk.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL),
        audit_notes=[
            f"Deterministic: {det_result.passed_checks}/{det_result.total_checks} passed",
            f"Semantic: {sem_result.deviations_found} deviations ({sem_result.high_risk_count} high-risk)",
            f"Risk Score: {risk.final_score} ({risk.risk_level.value})",
        ],
    )
