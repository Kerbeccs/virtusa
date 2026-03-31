"""
Generation Router — API endpoints for document assembly and export.

Endpoints:
  POST /api/generation/preview   Generate HTML preview
  POST /api/generation/export    Generate final document JSON

TASK-ID: TCS-API-004
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from models.trade import TradeJSON
from models.template import Clause
from services.generation_service import generate_confirmation_html, generate_confirmation_json
from services.validation_service import run_full_validation

router = APIRouter(prefix="/api/generation", tags=["generation"])


@router.post("/preview", response_class=HTMLResponse)
async def preview_confirmation(body: dict):
    """
    Generate an HTML preview of the trade confirmation.

    Input:
      trade_data: Trade JSON (required)
      clauses: List of clause objects (optional)
      run_validation: Whether to include validation results (default true)
      is_draft: Whether to show DRAFT watermark (default true)
    """
    trade_data = body.get("trade_data")
    if not trade_data:
        raise HTTPException(400, "trade_data is required")

    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    # Parse clauses if provided
    clauses = []
    for c_data in body.get("clauses", []):
        try:
            clauses.append(Clause(**c_data))
        except Exception:
            pass

    # Optionally run validation (now async)
    validation = None
    if body.get("run_validation", True):
        clause_texts = [c.text for c in clauses]
        validation = await run_full_validation(
            trade=trade,
            clause_texts=clause_texts,
        )

    html = generate_confirmation_html(
        trade=trade,
        clauses=clauses,
        validation=validation,
        is_draft=body.get("is_draft", True),
    )

    return HTMLResponse(content=html)


@router.post("/export")
async def export_confirmation(body: dict):
    """
    Generate the final confirmation as structured JSON.
    Includes trade data, clauses, and validation results.
    """
    trade_data = body.get("trade_data")
    if not trade_data:
        raise HTTPException(400, "trade_data is required")

    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    clauses = []
    for c_data in body.get("clauses", []):
        try:
            clauses.append(Clause(**c_data))
        except Exception:
            pass

    validation = None
    if body.get("run_validation", True):
        clause_texts = [c.text for c in clauses]
        validation = await run_full_validation(trade=trade, clause_texts=clause_texts)

    return generate_confirmation_json(
        trade=trade,
        clauses=clauses,
        validation=validation,
    )
