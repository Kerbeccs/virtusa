"""
Storage Service — Abstraction layer for Supabase (SQL) and Pinecone (Vector).

Follows Repository Pattern: each data domain gets clean CRUD methods.
Follows Interface Segregation: Supabase and Pinecone clients are separate.

TASK-ID: TCS-SVC-002
"""
from __future__ import annotations
import os
import json
import logging
from typing import Optional
from datetime import datetime

import httpx

logger = logging.getLogger(__name__)


# ─── Supabase Client ─────────────────────────────────────────────

class SupabaseClient:
    """
    REST client for Supabase PostgreSQL.
    Uses the PostgREST API directly via httpx for full control.
    """

    def __init__(self, url: str = "", anon_key: str = ""):
        self.url = url or os.getenv("SUPABASE_URL", "")
        self.anon_key = anon_key or os.getenv("SUPABASE_ANON_KEY", "")
        self.headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.anon_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        self._base = f"{self.url}/rest/v1"

    async def _request(self, method: str, path: str, **kwargs) -> list[dict]:
        """Make an authenticated request to Supabase REST API."""
        async with httpx.AsyncClient() as client:
            resp = await client.request(
                method,
                f"{self._base}{path}",
                headers=self.headers,
                **kwargs,
            )
            if resp.status_code >= 400:
                logger.error(f"Supabase {method} {path} → {resp.status_code}: {resp.text}")
                return []
            try:
                return resp.json() if resp.text else []
            except Exception:
                return []

    # ── Templates ──────────────────────────────────────────────

    async def insert_template(self, data: dict) -> dict:
        result = await self._request("POST", "/templates", json=data)
        return result[0] if result else {}

    async def get_templates(self, filters: Optional[dict] = None) -> list[dict]:
        params = {}
        if filters:
            for k, v in filters.items():
                params[k] = f"eq.{v}"
        return await self._request("GET", "/templates", params=params)

    async def get_template_by_id(self, template_id: str) -> Optional[dict]:
        result = await self._request("GET", f"/templates?id=eq.{template_id}")
        return result[0] if result else None

    # ── Clauses ────────────────────────────────────────────────

    async def insert_clause(self, data: dict) -> dict:
        result = await self._request("POST", "/clauses", json=data)
        return result[0] if result else {}

    async def insert_clauses_bulk(self, data_list: list[dict]) -> list[dict]:
        return await self._request("POST", "/clauses", json=data_list)

    async def get_clauses(self, filters: Optional[dict] = None) -> list[dict]:
        params = {}
        if filters:
            for k, v in filters.items():
                params[k] = f"eq.{v}"
        return await self._request("GET", "/clauses", params=params)

    async def get_clauses_by_type(self, clause_type: str) -> list[dict]:
        return await self._request("GET", f"/clauses?clause_type=eq.{clause_type}")

    async def get_clauses_by_jurisdiction(self, jurisdiction: str) -> list[dict]:
        return await self._request("GET", f"/clauses?jurisdiction=eq.{jurisdiction}")

    # ── Trades ─────────────────────────────────────────────────

    async def insert_trade(self, data: dict) -> dict:
        result = await self._request("POST", "/trades", json=data)
        return result[0] if result else {}

    async def get_trades(self) -> list[dict]:
        return await self._request("GET", "/trades?order=created_at.desc")

    async def get_trade_by_id(self, trade_id: str) -> Optional[dict]:
        result = await self._request("GET", f"/trades?id=eq.{trade_id}")
        return result[0] if result else None

    async def update_trade_status(self, trade_id: str, status: str) -> dict:
        result = await self._request(
            "PATCH", f"/trades?id=eq.{trade_id}", json={"status": status}
        )
        return result[0] if result else {}

    # ── Audit Log ──────────────────────────────────────────────

    async def log_audit(self, action: str, entity_type: str,
                        entity_id: str = "", details: dict = None) -> dict:
        data = {
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": json.dumps(details or {}),
        }
        result = await self._request("POST", "/audit_log", json=data)
        return result[0] if result else {}

    # ── Relationship Tables (Graph Simulation) ─────────────────

    async def get_clause_dependencies(self, clause_id: str) -> list[dict]:
        return await self._request(
            "GET", f"/clause_dependencies?clause_id=eq.{clause_id}"
        )

    async def get_regulations_for_jurisdiction(self, jurisdiction: str) -> list[dict]:
        return await self._request(
            "GET", f"/regulation_clauses?jurisdiction=eq.{jurisdiction}"
        )

    async def get_counterparty_preferences(self, counterparty: str) -> list[dict]:
        return await self._request(
            "GET", f"/counterparty_preferences?counterparty=eq.{counterparty}"
        )

    async def insert_clause_dependency(self, clause_id: str, depends_on: str) -> dict:
        result = await self._request(
            "POST", "/clause_dependencies",
            json={"clause_id": clause_id, "depends_on": depends_on}
        )
        return result[0] if result else {}

    async def insert_regulation_clause(self, regulation_name: str,
                                        jurisdiction: str, clause_id: str) -> dict:
        result = await self._request(
            "POST", "/regulation_clauses",
            json={
                "regulation_name": regulation_name,
                "jurisdiction": jurisdiction,
                "satisfied_by": clause_id,
            }
        )
        return result[0] if result else {}


# ─── Pinecone Client ─────────────────────────────────────────────

class PineconeClient:
    """
    Client for Pinecone vector database operations.
    Uses the Pinecone Inference API (integrated embeddings via llama-text-embed-v2).
    Supports search, upsert, and reranking.
    """

    def __init__(self, index_name: str = "virtusa"):
        self.index_name = index_name
        self.api_key = os.getenv("PINECONE_API_KEY", "")
        self.host = os.getenv("PINECONE_HOST", "")
        self.clause_ns = "clauses"
        self.template_ns = "templates"

    def _headers(self) -> dict:
        return {
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
            "X-Pinecone-API-Version": "2025-01",
        }

    async def search_records(
        self, namespace: str, query_text: str, top_k: int = 5
    ) -> list[dict]:
        """
        Search for similar records using integrated embeddings.
        Uses Pinecone's /records/namespaces/{ns}/search endpoint.
        Returns list of {id, score, fields} dicts.
        """
        url = f"{self.host}/records/namespaces/{namespace}/search"
        body = {
            "query": {
                "inputs": {"text": query_text},
                "top_k": top_k,
            }
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, json=body, headers=self._headers())
                if resp.status_code >= 400:
                    logger.error(f"Pinecone search error [{namespace}]: {resp.status_code} {resp.text}")
                    return []
                data = resp.json()
                # Pinecone returns {"result": {"hits": [...]}}
                hits = data.get("result", {}).get("hits", [])
                return [
                    {
                        "id": h.get("_id", ""),
                        "score": h.get("_score", 0.0),
                        "fields": h.get("fields", {}),
                    }
                    for h in hits
                ]
        except Exception as e:
            logger.error(f"Pinecone search exception: {e}")
            return []

    async def upsert_records(
        self, namespace: str, records: list[dict]
    ) -> bool:
        """
        Upsert records into Pinecone. Each record must have _id and text fields.
        Uses integrated embeddings (llama-text-embed-v2 auto-embeds the text field).
        Format: NDJSON (newline-delimited JSON) as required by Pinecone.
        """
        import json as _json
        url = f"{self.host}/records/namespaces/{namespace}/upsert"
        # Build NDJSON body — one JSON object per line
        ndjson_lines = [_json.dumps(rec) for rec in records]
        body = "\n".join(ndjson_lines)
        headers = self._headers()
        headers["Content-Type"] = "application/x-ndjson"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, content=body, headers=headers)
                if resp.status_code >= 400:
                    logger.error(f"Pinecone upsert error [{namespace}]: {resp.status_code} {resp.text}")
                    return False
                return True
        except Exception as e:
            logger.error(f"Pinecone upsert exception: {e}")
            return False

    async def rerank_documents(
        self, query: str, documents: list[str], top_n: int = 5
    ) -> list[dict]:
        """
        Rerank documents against a query using Pinecone's Rerank API.
        Uses bge-reranker-v2-m3 model for semantic similarity scoring.
        Returns list of {index, score, document} dicts sorted by relevance.
        """
        url = "https://api.pinecone.io/rerank"
        body = {
            "model": "bge-reranker-v2-m3",
            "query": query,
            "documents": documents,
            "top_n": min(top_n, len(documents)),
            "return_documents": True,
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, json=body, headers=self._headers())
                if resp.status_code >= 400:
                    logger.error(f"Pinecone rerank error: {resp.status_code} {resp.text}")
                    return []
                data = resp.json()
                return data.get("data", [])
        except Exception as e:
            logger.error(f"Pinecone rerank exception: {e}")
            return []

    def get_index_name(self) -> str:
        return self.index_name

    def get_clause_namespace(self) -> str:
        return self.clause_ns

    def get_template_namespace(self) -> str:
        return self.template_ns


# ─── Factory ──────────────────────────────────────────────────────

_supabase_instance: Optional[SupabaseClient] = None
_pinecone_instance: Optional[PineconeClient] = None


def get_supabase() -> SupabaseClient:
    """Singleton factory for SupabaseClient."""
    global _supabase_instance
    if _supabase_instance is None:
        _supabase_instance = SupabaseClient()
    return _supabase_instance


def get_pinecone() -> PineconeClient:
    """Singleton factory for PineconeClient."""
    global _pinecone_instance
    if _pinecone_instance is None:
        _pinecone_instance = PineconeClient()
    return _pinecone_instance
