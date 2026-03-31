"""
Trade Confirmation System — FastAPI Application Entry Point.

This is the main server file that wires together all components:
  - Parser Service (XML → JSON)
  - Retrieval Engine (template matching)
  - Validation Engine (deterministic + semantic)
  - Generation Service (document assembly)

TASK-ID: TCS-MAIN-001
"""
import logging
import os
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import load_config
from routers import trades, templates, validation, generation

# ─── Logging Setup ────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("tcs")

# ─── App Configuration ────────────────────────────────────────────

config = load_config()
app_cfg = config["app"]

app = FastAPI(
    title=app_cfg.app_name,
    version=app_cfg.version,
    description=(
        "AI-driven Trade Confirmation System that automates confirmation creation "
        "using intelligent template retrieval, dual validation (deterministic + semantic), "
        "and risk-scored document generation."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS ─────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Dev: allow all; restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Register Routers ────────────────────────────────────────────

app.include_router(trades.router)
app.include_router(templates.router)
app.include_router(validation.router)
app.include_router(generation.router)

# ─── Health Check ─────────────────────────────────────────────────

@app.get("/api/health")
async def health_check():
    """System health check endpoint."""
    return {
        "status": "healthy",
        "service": app_cfg.app_name,
        "version": app_cfg.version,
    }


@app.get("/api/config")
async def get_config():
    """Return non-sensitive app configuration for the frontend."""
    return {
        "app_name": app_cfg.app_name,
        "version": app_cfg.version,
        "validation_thresholds": {
            "semantic_warning": config["validation"].semantic_similarity_warning,
            "semantic_critical": config["validation"].semantic_similarity_critical,
            "risk_auto_approve": config["validation"].risk_auto_approve_max,
            "risk_review": config["validation"].risk_review_max,
            "risk_require_review": config["validation"].risk_require_review_max,
        },
    }


# ─── Startup / Shutdown ──────────────────────────────────────────

@app.on_event("startup")
async def on_startup():
    logger.info(f"🚀 {app_cfg.app_name} v{app_cfg.version} starting...")
    logger.info(f"📝 API docs at http://localhost:{app_cfg.port}/docs")


@app.on_event("shutdown")
async def on_shutdown():
    logger.info("👋 Shutting down Trade Confirmation System")


# ─── Main Entry ───────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=app_cfg.host,
        port=app_cfg.port,
        reload=app_cfg.debug,
    )
