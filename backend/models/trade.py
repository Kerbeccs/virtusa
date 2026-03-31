"""
Trade data models — Pydantic schemas for trade JSON structure.
Maps to FpML 5.12 core fields for confirmation processing.

TASK-ID: TCS-MODEL-001
"""
from __future__ import annotations
from datetime import date
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ─── Enums ────────────────────────────────────────────────────────

class ProductType(str, Enum):
    """Supported derivative product types."""
    IRS = "IRS"                     # Interest Rate Swap
    FX_FORWARD = "FX_FORWARD"      # FX Forward
    FX_SWAP = "FX_SWAP"            # FX Swap
    CDS = "CDS"                     # Credit Default Swap
    EQUITY_SWAP = "EQUITY_SWAP"    # Equity Swap
    COMMODITY = "COMMODITY"         # Commodity Derivative
    SWAPTION = "SWAPTION"          # Swaption


class AssetClass(str, Enum):
    """Asset class categories."""
    INTEREST_RATE = "Interest Rate"
    FX = "Foreign Exchange"
    CREDIT = "Credit"
    EQUITY = "Equity"
    COMMODITY = "Commodity"


class TradeStatus(str, Enum):
    """Trade processing status."""
    PENDING = "pending"
    PARSED = "parsed"
    VALIDATED = "validated"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


# ─── Sub-models ───────────────────────────────────────────────────

class PartyInfo(BaseModel):
    """Counterparty information within a trade."""
    party_id: str = Field(..., description="Unique identifier for the party")
    name: str = Field(..., description="Legal entity name")
    role: str = Field(default="counterparty", description="Role: counterparty | executing_broker | clearing_house")
    lei_code: Optional[str] = Field(None, description="Legal Entity Identifier (LEI)")
    jurisdiction: Optional[str] = Field(None, description="Governing jurisdiction code")


class NotionalAmount(BaseModel):
    """Notional principal amount."""
    amount: float = Field(..., gt=0, description="Notional value")
    currency: str = Field(..., min_length=3, max_length=3, description="ISO 4217 currency code")


class TradeDates(BaseModel):
    """Key dates for a trade."""
    trade_date: date = Field(..., description="Date trade was executed")
    effective_date: date = Field(..., description="Date trade becomes effective")
    maturity_date: date = Field(..., description="Date trade matures/terminates")
    settlement_date: Optional[date] = Field(None, description="Settlement date if applicable")


class PaymentTerms(BaseModel):
    """Payment schedule and conventions."""
    payment_frequency: str = Field(default="Quarterly", description="Payment frequency: Monthly/Quarterly/Semi-Annual/Annual")
    day_count_convention: str = Field(default="ACT/360", description="Day count basis")
    business_day_convention: str = Field(default="ModifiedFollowing", description="Business day adjustment")
    payment_currency: Optional[str] = Field(None, description="Payment currency if different from notional")


class FixedLeg(BaseModel):
    """Fixed leg details for swaps."""
    fixed_rate: float = Field(..., description="Fixed rate as decimal (e.g., 0.025 = 2.5%)")
    notional: NotionalAmount
    payment_terms: PaymentTerms = Field(default_factory=PaymentTerms)


class FloatingLeg(BaseModel):
    """Floating leg details for swaps."""
    reference_rate: str = Field(default="SOFR", description="Floating rate index (SOFR, EURIBOR, etc.)")
    spread: float = Field(default=0.0, description="Spread over reference rate")
    notional: NotionalAmount
    payment_terms: PaymentTerms = Field(default_factory=PaymentTerms)
    reset_frequency: str = Field(default="Quarterly", description="Rate reset frequency")


class LegalInfo(BaseModel):
    """Legal and documentation references."""
    governing_law: str = Field(default="English Law", description="Governing law jurisdiction")
    master_agreement: str = Field(default="ISDA 2002", description="Master agreement type")
    master_agreement_date: Optional[date] = Field(None, description="Date master agreement was signed")
    credit_support_annex: Optional[str] = Field(None, description="CSA reference if applicable")
    contractual_definitions: str = Field(default="ISDA 2021", description="Definitions booklet version")


# ─── Main Trade Model ────────────────────────────────────────────

class TradeJSON(BaseModel):
    """
    Standardized trade JSON structure.
    Maps to FpML 5.12 dataDocument > trade elements.

    This is THE core data model — every trade flowing through the system
    gets normalized to this shape before retrieval, validation, or generation.
    """
    trade_id: str = Field(..., description="Unique trade identifier")
    product_type: ProductType = Field(..., description="Derivative product type")
    asset_class: AssetClass = Field(..., description="Asset class category")
    dates: TradeDates = Field(..., description="Trade lifecycle dates")
    notional: NotionalAmount = Field(..., description="Primary notional amount")
    parties: list[PartyInfo] = Field(..., min_length=2, description="Trade counterparties (min 2)")
    legal: LegalInfo = Field(default_factory=LegalInfo, description="Legal documentation info")
    fixed_leg: Optional[FixedLeg] = Field(None, description="Fixed leg (for swaps)")
    floating_leg: Optional[FloatingLeg] = Field(None, description="Floating leg (for swaps)")
    additional_terms: Optional[dict] = Field(None, description="Product-specific additional fields")


class TradeInput(BaseModel):
    """Input model for trade upload — accepts XML string or structured JSON."""
    xml_content: Optional[str] = Field(None, description="Raw FpML XML string")
    trade_json: Optional[TradeJSON] = Field(None, description="Pre-structured trade JSON")
    source: str = Field(default="manual", description="Input source: manual | upload | api")


class TradeRecord(BaseModel):
    """Database-stored trade record with metadata."""
    id: Optional[str] = Field(None, description="Database UUID")
    trade_id: str
    trade_json: dict
    source_xml: Optional[str] = None
    status: TradeStatus = TradeStatus.PENDING
    created_at: Optional[str] = None
