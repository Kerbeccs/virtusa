"""
Templates Router — API endpoints for template and clause management.

Endpoints:
  POST /api/templates/retrieve   Find matching templates for a trade
  GET  /api/templates            List all templates
  POST /api/templates            Create a template
  GET  /api/clauses              List all clauses
  POST /api/clauses              Create a clause

TASK-ID: TCS-API-002
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from typing import Optional

from models.trade import TradeJSON
from models.template import Template, TemplateCreate, ClauseCreate, Clause
from services.retrieval_service import retrieve_templates, retrieve_clauses_for_trade
from services.storage_service import get_supabase

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.post("/retrieve")
async def find_matching_templates(trade_data: dict):
    """
    Find the best templates for a given trade.

    Input: Trade JSON (matching TradeJSON schema)
    Output: Ranked list of matching templates with scores

    This is the entry point for Machine 1 (Intelligent Retrieval).
    """
    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    ranked = await retrieve_templates(trade)
    return {
        "trade_id": trade.trade_id,
        "results": [r.model_dump(mode="json") for r in ranked],
        "count": len(ranked),
    }


@router.post("/retrieve-clauses")
async def find_clauses_for_trade(trade_data: dict):
    """
    Retrieve required clauses for a trade when no template exists.
    Assembles clauses based on product type, jurisdiction, and dependencies.
    """
    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    clauses = await retrieve_clauses_for_trade(trade)
    return {
        "trade_id": trade.trade_id,
        "clauses": [c.model_dump(mode="json") for c in clauses],
        "count": len(clauses),
    }


@router.get("/")
async def list_templates(
    product_type: Optional[str] = None,
    jurisdiction: Optional[str] = None,
):
    """List all templates, optionally filtered."""
    db = get_supabase()
    filters = {}
    if product_type:
        filters["product_type"] = product_type
    if jurisdiction:
        filters["jurisdiction"] = jurisdiction
    templates = await db.get_templates(filters if filters else None)
    return {"templates": templates, "count": len(templates)}


@router.post("/")
async def create_template(data: TemplateCreate):
    """Create a new confirmation template."""
    db = get_supabase()
    result = await db.insert_template(data.model_dump())
    await db.log_audit(
        action="template_created",
        entity_type="template",
        entity_id=result.get("id", ""),
        details={"name": data.name},
    )
    return {"status": "success", "template": result}


# ─── Clause Endpoints ─────────────────────────────────────────────

@router.get("/clauses")
async def list_clauses(
    clause_type: Optional[str] = None,
    jurisdiction: Optional[str] = None,
):
    """List all clauses, optionally filtered."""
    db = get_supabase()
    if clause_type:
        clauses = await db.get_clauses_by_type(clause_type)
    elif jurisdiction:
        clauses = await db.get_clauses_by_jurisdiction(jurisdiction)
    else:
        clauses = await db.get_clauses()
    return {"clauses": clauses, "count": len(clauses)}


@router.post("/clauses")
async def create_clause(data: ClauseCreate):
    """Create a new legal clause."""
    db = get_supabase()
    result = await db.insert_clause(data.model_dump())
    return {"status": "success", "clause": result}
