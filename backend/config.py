"""
Configuration module for the Trade Confirmation System.
Loads environment variables and provides app-wide settings.
Follows Single Responsibility Principle — config only.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (one level above backend/)
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)


@dataclass(frozen=True)
class SupabaseConfig:
    """Supabase connection settings."""
    url: str = ""
    anon_key: str = ""


@dataclass(frozen=True)
class PineconeConfig:
    """Pinecone vector database settings."""
    api_key: str = ""
    index_name: str = "virtusa"
    clause_namespace: str = "clauses"
    template_namespace: str = "templates"


@dataclass(frozen=True)
class AppConfig:
    """Application-level settings."""
    app_name: str = "Meta TCE"
    version: str = "1.0.0"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list = field(default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"])


@dataclass(frozen=True)
class ValidationConfig:
    """Thresholds for the dual validation engine."""
    semantic_similarity_warning: float = 0.85
    semantic_similarity_critical: float = 0.70
    risk_auto_approve_max: int = 20
    risk_review_max: int = 50
    risk_require_review_max: int = 80


def load_config():
    """Load configuration from environment variables with defaults."""
    return {
        "supabase": SupabaseConfig(
            url=os.getenv("SUPABASE_URL", ""),
            anon_key=os.getenv("SUPABASE_ANON_KEY", ""),
        ),
        "pinecone": PineconeConfig(
            api_key=os.getenv("PINECONE_API_KEY", ""),
            index_name=os.getenv("PINECONE_INDEX", "virtusa"),
        ),
        "app": AppConfig(
            debug=os.getenv("DEBUG", "true").lower() == "true",
        ),
        "validation": ValidationConfig(),
    }
