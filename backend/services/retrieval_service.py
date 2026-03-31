"""
Retrieval Service — Intelligent template and clause retrieval engine.

Machine 1 of the system: finds the best template for any trade using
a combination of relationship filtering (graph simulation) and vector
similarity search (Pinecone).

TASK-ID: TCS-SVC-003

Flow:
  1. Graph Filter → narrow candidates by product_type + jurisdiction
  2. Vector Search → semantic similarity via Pinecone (llama-text-embed-v2)
  3. Merge & Rank → combined scoring (0.4 graph + 0.6 vector)
"""
from __future__ import annotations
import logging
from typing import Optional

from models.trade import TradeJSON
from models.template import Template, RankedTemplate, Clause
from services.storage_service import get_supabase, get_pinecone

logger = logging.getLogger(__name__)


# ─── Template Retrieval ───────────────────────────────────────────

async def retrieve_templates(
    trade: TradeJSON,
    top_k: int = 5,
) -> list[RankedTemplate]:
    """
    Find the best matching templates for a trade.

    Algorithm:
      Step 1: Query Supabase for templates matching product_type + jurisdiction
      Step 2: Search Pinecone for semantically similar templates (vector search)
      Step 3: Merge results, combine scores, and return top-K

    Args:
        trade: Standardized trade JSON
        top_k: Number of results to return

    Returns:
        List of RankedTemplate with scores and match reasons
    """
    db = get_supabase()
    pc = get_pinecone()
    ranked_results: list[RankedTemplate] = []

    # ── Step 1: Relationship-based filtering (graph simulation) ──
    graph_candidates = await db.get_templates(
        filters={"product_type": trade.product_type.value}
    )

    jurisdiction_candidates = await db.get_templates(
        filters={"jurisdiction": trade.legal.governing_law}
    )

    # Deduplicate by ID
    seen_ids = set()
    all_candidates = []
    for t in graph_candidates + jurisdiction_candidates:
        tid = t.get("id", "")
        if tid not in seen_ids:
            seen_ids.add(tid)
            all_candidates.append(t)

    # ── Step 2: Pinecone vector search ───────────────────────────
    # Build search query from trade characteristics
    counterparty_names = ", ".join(p.name for p in trade.parties)
    search_query = (
        f"{trade.product_type.value} trade confirmation. "
        f"Jurisdiction: {trade.legal.governing_law}. "
        f"Counterparties: {counterparty_names}. "
        f"Asset class: {trade.asset_class.value}."
    )

    vector_hits = await pc.search_records(
        namespace=pc.template_ns,
        query_text=search_query,
        top_k=top_k * 2,  # Over-fetch for better merge
    )

    # Build a map: template_id → vector_score
    vector_scores = {}
    vector_templates = {}
    for hit in vector_hits:
        hit_id = hit.get("id", "")
        vector_scores[hit_id] = hit.get("score", 0.0)
        vector_templates[hit_id] = hit.get("fields", {})

    logger.info(
        f"Retrieval: {len(all_candidates)} graph candidates, "
        f"{len(vector_hits)} vector hits for query: '{search_query[:80]}...'"
    )

    # ── Step 3: Merge & Score ────────────────────────────────────
    # Add graph candidates with their graph + vector scores
    for t_data in all_candidates:
        graph_score = 0.0
        reasons = []

        # Product type match
        if t_data.get("product_type") == trade.product_type.value:
            graph_score += 0.5
            reasons.append(f"Product type match: {trade.product_type.value}")

        # Jurisdiction match
        if t_data.get("jurisdiction") == trade.legal.governing_law:
            graph_score += 0.3
            reasons.append(f"Jurisdiction match: {trade.legal.governing_law}")

        # Counterparty match
        trade_counterparties = [p.name for p in trade.parties]
        if t_data.get("counterparty") in trade_counterparties:
            graph_score += 0.2
            reasons.append(f"Counterparty match: {t_data.get('counterparty')}")

        # Look up vector score
        tid = str(t_data.get("id", ""))
        v_score = vector_scores.get(tid, 0.0)
        if v_score > 0:
            reasons.append(f"Vector similarity: {v_score:.1%}")

        # Combined score: weighted merge
        combined = 0.4 * graph_score + 0.6 * v_score

        template = Template(
            id=t_data.get("id"),
            name=t_data.get("name", ""),
            product_type=t_data.get("product_type", ""),
            jurisdiction=t_data.get("jurisdiction", ""),
            counterparty=t_data.get("counterparty"),
            content=t_data.get("content", ""),
            clause_ids=t_data.get("clause_ids", []),
            version=t_data.get("version", 1),
        )

        ranked_results.append(RankedTemplate(
            template=template,
            graph_score=graph_score,
            vector_score=v_score,
            combined_score=combined,
            match_reasons=reasons,
        ))

    # Add vector-only hits (not already in graph results)
    for hit in vector_hits:
        hit_id = hit.get("id", "")
        if hit_id not in seen_ids and hit_id:
            fields = hit.get("fields", {})
            v_score = hit.get("score", 0.0)
            template = Template(
                id=hit_id,
                name=fields.get("template_name", ""),
                product_type=fields.get("product_type", ""),
                jurisdiction=fields.get("jurisdiction", ""),
                counterparty=fields.get("counterparty"),
                content=fields.get("text", ""),
                clause_ids=[],
                version=1,
            )
            ranked_results.append(RankedTemplate(
                template=template,
                graph_score=0.0,
                vector_score=v_score,
                combined_score=0.6 * v_score,
                match_reasons=[f"Vector similarity: {v_score:.1%}"],
            ))
            seen_ids.add(hit_id)

    # Sort by combined score descending
    ranked_results.sort(key=lambda r: r.combined_score, reverse=True)

    return ranked_results[:top_k]


# ─── Clause Retrieval ─────────────────────────────────────────────

async def retrieve_clauses_for_trade(
    trade: TradeJSON,
) -> list[Clause]:
    """
    Assemble required clauses for a trade when no template exists.

    Algorithm:
      Step 1: Identify required clause types from product + jurisdiction
      Step 2: Fetch matching clauses from Supabase
      Step 3: Check dependencies and add required clauses

    Returns:
        List of Clause objects needed for the confirmation
    """
    db = get_supabase()
    result_clauses: list[Clause] = []
    seen_ids = set()

    # Step 1: Determine required clause types based on product
    required_types = ["payment", "termination", "legal", "representation"]

    # Add product-specific types
    if trade.product_type.value in ("IRS", "SWAPTION"):
        required_types.append("disclosure")
    if trade.product_type.value == "CDS":
        required_types.extend(["default_event", "collateral"])

    # Step 2: Add jurisdiction-specific regulatory clauses
    jurisdiction = trade.legal.governing_law
    regulations = await db.get_regulations_for_jurisdiction(jurisdiction)

    for reg in regulations:
        clause_id = reg.get("satisfied_by")
        if clause_id and clause_id not in seen_ids:
            # Fetch the actual clause
            all_clauses = await db.get_clauses()
            for c in all_clauses:
                if c.get("id") == clause_id:
                    result_clauses.append(Clause(**c))
                    seen_ids.add(clause_id)
                    break

    # Step 3: Fetch clauses by required types
    for ctype in required_types:
        clauses = await db.get_clauses_by_type(ctype)
        for c in clauses:
            cid = c.get("id", "")
            if cid not in seen_ids:
                # Check jurisdiction compatibility
                clause_juris = c.get("jurisdiction")
                if clause_juris is None or clause_juris == jurisdiction:
                    result_clauses.append(Clause(**c))
                    seen_ids.add(cid)

    # Step 4: Resolve dependencies
    deps_to_add = []
    for clause in result_clauses:
        if clause.id:
            deps = await db.get_clause_dependencies(clause.id)
            for dep in deps:
                dep_id = dep.get("depends_on")
                if dep_id and dep_id not in seen_ids:
                    deps_to_add.append(dep_id)

    # Fetch dependent clauses
    if deps_to_add:
        all_clauses = await db.get_clauses()
        for c in all_clauses:
            if c.get("id") in deps_to_add and c.get("id") not in seen_ids:
                result_clauses.append(Clause(**c))
                seen_ids.add(c.get("id"))

    return result_clauses


# ─── Counterparty Preferences ────────────────────────────────────

async def get_counterparty_preferred_clauses(
    counterparty_name: str,
) -> list[str]:
    """
    Get clause IDs preferred by a specific counterparty.
    Used to customize template selection.
    """
    db = get_supabase()
    prefs = await db.get_counterparty_preferences(counterparty_name)
    return [p.get("preferred_clause", "") for p in prefs if p.get("preferred_clause")]
