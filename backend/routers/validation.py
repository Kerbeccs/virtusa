"""
Validation Router — API endpoints for the Dual Validation Engine.

Endpoints:
  POST /api/validation/run             Full dual validation
  POST /api/validation/deterministic   Deterministic-only validation
  POST /api/validation/semantic        Semantic-only comparison

TASK-ID: TCS-API-003
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from typing import Optional

from models.trade import TradeJSON
from services.validation_service import (
    run_full_validation,
    run_deterministic_validation,
    run_semantic_validation,
)

router = APIRouter(prefix="/api/validation", tags=["validation"])


@router.post("/run")
async def full_validation(body: dict):
    """
    Run the complete dual validation pipeline.

    Input:
      trade_data: Trade JSON (required)
      template_clauses: List of {type, text} from template (optional)
      trade_clauses: List of {type, text} from trade (optional)
      clause_texts: List of clause text strings for regulatory check (optional)
      counterparty_risk: "high" or "normal" (optional, default "normal")

    Output:
      DeviationReport with deterministic + semantic + risk scoring
    """
    trade_data = body.get("trade_data")
    if not trade_data:
        raise HTTPException(400, "trade_data is required")

    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    report = await run_full_validation(
        trade=trade,
        template_clauses=body.get("template_clauses"),
        trade_clauses=body.get("trade_clauses"),
        clause_texts=body.get("clause_texts"),
        counterparty_risk=body.get("counterparty_risk", "normal"),
    )

    return report.model_dump(mode="json")


@router.post("/deterministic")
async def deterministic_only(body: dict):
    """Run only deterministic validation checks."""
    trade_data = body.get("trade_data")
    if not trade_data:
        raise HTTPException(400, "trade_data is required")

    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    result = run_deterministic_validation(
        trade=trade,
        clause_texts=body.get("clause_texts"),
    )

    return result.model_dump(mode="json")


@router.post("/semantic")
async def semantic_only(body: dict):
    """Run only semantic similarity comparison using Pinecone Rerank API."""
    template_clauses = body.get("template_clauses", [])
    trade_clauses = body.get("trade_clauses", [])

    if not template_clauses or not trade_clauses:
        raise HTTPException(400, "Both template_clauses and trade_clauses are required")

    result = await run_semantic_validation(template_clauses, trade_clauses)
    return result.model_dump(mode="json")
