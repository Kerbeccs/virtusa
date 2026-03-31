"""
Trades Router — API endpoints for trade management.

Endpoints:
  POST /api/trades/upload         Upload FpML XML or trade JSON
  POST /api/trades/parse-preview  Parse without storing (preview)
  POST /api/trades/process        Full automated pipeline (Iteration 3)
  GET  /api/trades                List all trades
  GET  /api/trades/{id}           Get specific trade

TASK-ID: TCS-API-001
"""
from __future__ import annotations
import json as _json
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from typing import Optional

from models.trade import TradeJSON, TradeInput, TradeStatus
from services.parser_service import parse_fpml_xml, parse_trade_json_input
from services.retrieval_service import retrieve_templates, retrieve_clauses_for_trade
from services.validation_service import run_full_validation
from services.generation_service import generate_confirmation_html, generate_confirmation_json
from services.storage_service import get_supabase

router = APIRouter(prefix="/api/trades", tags=["trades"])


@router.post("/upload")
async def upload_trade(
    xml_file: Optional[UploadFile] = File(None),
    trade_json: Optional[str] = Form(None),
    source: str = Form("manual"),
):
    """
    Upload a trade — either as FpML XML file or structured JSON.

    The system will:
      1. Parse the input into standardized TradeJSON
      2. Store the trade in the database
      3. Return the parsed trade data

    Input options:
      - Upload an XML file (FpML 5.12 format)
      - Paste trade JSON in the form field
    """
    db = get_supabase()
    parsed_trade: Optional[TradeJSON] = None
    source_xml: Optional[str] = None

    try:
        if xml_file:
            # Parse FpML XML
            content = await xml_file.read()
            source_xml = content.decode("utf-8")
            parsed_trade = parse_fpml_xml(source_xml)
        elif trade_json:
            # Parse JSON input
            data = _json.loads(trade_json)
            parsed_trade = parse_trade_json_input(data)
        else:
            raise HTTPException(400, "Provide either an XML file or trade JSON")
    except ValueError as e:
        raise HTTPException(400, f"Parse error: {e}")
    except Exception as e:
        raise HTTPException(400, f"Invalid input: {e}")

    # Store in database
    trade_record = {
        "trade_id": parsed_trade.trade_id,
        "trade_json": parsed_trade.model_dump(mode="json"),
        "source_xml": source_xml,
        "status": TradeStatus.PARSED.value,
    }
    stored = await db.insert_trade(trade_record)

    # Audit log
    await db.log_audit(
        action="trade_uploaded",
        entity_type="trade",
        entity_id=stored.get("id", ""),
        details={"trade_id": parsed_trade.trade_id, "source": source},
    )

    return {
        "status": "success",
        "message": f"Trade {parsed_trade.trade_id} parsed and stored",
        "trade": parsed_trade.model_dump(mode="json"),
        "database_id": stored.get("id"),
    }


@router.post("/parse-preview")
async def parse_preview(
    xml_content: Optional[str] = Form(None),
    json_content: Optional[str] = Form(None),
):
    """
    Parse trade data without storing — for preview and testing.
    """
    try:
        if xml_content:
            trade = parse_fpml_xml(xml_content)
        elif json_content:
            trade = parse_trade_json_input(_json.loads(json_content))
        else:
            raise HTTPException(400, "Provide XML or JSON content")
        return {"status": "success", "trade": trade.model_dump(mode="json")}
    except Exception as e:
        raise HTTPException(400, f"Parse error: {e}")


@router.post("/process")
async def process_trade(body: dict):
    """
    FULL AUTOMATED PIPELINE (Iteration 3)

    Runs the entire trade confirmation workflow in one call:
      1. Parse trade data
      2. Retrieve best matching templates (vector + graph search)
      3. Retrieve required clauses (jurisdiction + product-specific)
      4. Run dual validation (deterministic + semantic + risk scoring)
      5. Generate pre-populated confirmation document

    Input:
      trade_data: Trade JSON dict (required)

    Returns:
      Complete pipeline output: trade, templates, clauses, validation, document HTML
    """
    db = get_supabase()

    trade_data = body.get("trade_data")
    if not trade_data:
        raise HTTPException(400, "trade_data is required")

    try:
        trade = TradeJSON(**trade_data)
    except Exception as e:
        raise HTTPException(400, f"Invalid trade data: {e}")

    # ── Step 1: Store trade ───────────────────────────────────────
    trade_record = {
        "trade_id": trade.trade_id,
        "trade_json": trade.model_dump(mode="json"),
        "status": TradeStatus.PARSED.value,
    }
    stored = await db.insert_trade(trade_record)
    db_id = stored.get("id", "")

    # ── Step 2: Retrieve templates ────────────────────────────────
    ranked_templates = await retrieve_templates(trade, top_k=5)

    # ── Step 3: Retrieve clauses ──────────────────────────────────
    clauses = await retrieve_clauses_for_trade(trade)
    clause_texts = [c.text for c in clauses]

    # ── Step 4: Run dual validation ───────────────────────────────
    validation = await run_full_validation(
        trade=trade,
        clause_texts=clause_texts,
    )

    # Update trade status
    new_status = "validated" if not validation.requires_human_review else "pending_review"
    await db.update_trade_status(db_id, new_status)

    # ── Step 5: Generate confirmation document ────────────────────
    document_html = generate_confirmation_html(
        trade=trade,
        clauses=clauses,
        validation=validation,
        is_draft=True,
    )

    # Audit log
    await db.log_audit(
        action="trade_processed_pipeline",
        entity_type="trade",
        entity_id=db_id,
        details={
            "trade_id": trade.trade_id,
            "templates_found": len(ranked_templates),
            "clauses_retrieved": len(clauses),
            "risk_score": validation.risk.final_score,
            "risk_level": validation.risk.risk_level.value,
        },
    )

    return {
        "status": "success",
        "trade": trade.model_dump(mode="json"),
        "database_id": db_id,
        "templates": {
            "results": [r.model_dump(mode="json") for r in ranked_templates],
            "count": len(ranked_templates),
        },
        "clauses": {
            "clauses": [c.model_dump(mode="json") for c in clauses],
            "count": len(clauses),
        },
        "validation": validation.model_dump(mode="json"),
        "document_html": document_html,
        "pipeline_summary": {
            "trade_id": trade.trade_id,
            "product_type": trade.product_type.value,
            "jurisdiction": trade.legal.governing_law,
            "templates_matched": len(ranked_templates),
            "clauses_assembled": len(clauses),
            "risk_score": validation.risk.final_score,
            "risk_level": validation.risk.risk_level.value,
            "requires_review": validation.requires_human_review,
            "recommendation": validation.risk.recommendation,
        },
    }


@router.get("/")
async def list_trades():
    """List all stored trades, most recent first."""
    db = get_supabase()
    trades = await db.get_trades()
    return {"trades": trades, "count": len(trades)}


@router.get("/{trade_db_id}")
async def get_trade(trade_db_id: str):
    """Get a specific trade by its database UUID."""
    db = get_supabase()
    trade = await db.get_trade_by_id(trade_db_id)
    if not trade:
        raise HTTPException(404, "Trade not found")
    return trade
