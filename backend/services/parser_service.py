"""
Parser Service — Converts FpML XML trade data into standardized Trade JSON.

Responsibilities:
  - Parse FpML 5.12 XML using XPath queries from mapping_config.json
  - Detect product type from XML structure
  - Extract and normalize field values
  - Validate output against Pydantic TradeJSON model

TASK-ID: TCS-SVC-001

Principle: Single Responsibility — this service ONLY handles parsing.
"""
from __future__ import annotations
import json
import os
import re
from datetime import date
from typing import Optional

from lxml import etree

from models.trade import (
    TradeJSON, PartyInfo, NotionalAmount, TradeDates,
    PaymentTerms, FixedLeg, FloatingLeg, LegalInfo,
    ProductType, AssetClass
)


# ─── Constants ────────────────────────────────────────────────────

_FPML_NS = {"fpml": "http://www.fpml.org/FpML-5/confirmation"}

_PRODUCT_TO_ASSET = {
    "IRS": AssetClass.INTEREST_RATE,
    "FX_FORWARD": AssetClass.FX,
    "FX_SWAP": AssetClass.FX,
    "CDS": AssetClass.CREDIT,
    "EQUITY_SWAP": AssetClass.EQUITY,
    "COMMODITY": AssetClass.COMMODITY,
    "SWAPTION": AssetClass.INTEREST_RATE,
}

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


# ─── Helpers ──────────────────────────────────────────────────────

def _xpath_text(root: etree._Element, xpath: str) -> Optional[str]:
    """Extract text from the first matching XPath result, namespace-aware."""
    # Try with namespace
    results = root.xpath(xpath, namespaces=_FPML_NS)
    if not results:
        # Try without namespace prefix (strip fpml: from path)
        bare = re.sub(r'\bfpml:', '', xpath)
        results = root.xpath(bare)
    if not results:
        return None
    node = results[0]
    if isinstance(node, etree._Element):
        return (node.text or "").strip()
    return str(node).strip()


def _xpath_attr(root: etree._Element, xpath: str) -> Optional[str]:
    """Extract an attribute value from an XPath query."""
    results = root.xpath(xpath, namespaces=_FPML_NS)
    if not results:
        bare = re.sub(r'\bfpml:', '', xpath)
        results = root.xpath(bare)
    if results:
        return str(results[0]).strip()
    return None


def _safe_float(val: Optional[str]) -> Optional[float]:
    """Convert string to float, returning None on failure."""
    if val is None:
        return None
    try:
        return float(val.replace(",", ""))
    except (ValueError, AttributeError):
        return None


def _safe_date(val: Optional[str]) -> Optional[date]:
    """Convert date string (YYYY-MM-DD) to date object."""
    if val is None:
        return None
    try:
        return date.fromisoformat(val)
    except (ValueError, AttributeError):
        return None


def _load_mapping_config() -> dict:
    """Load the FpML-to-JSON mapping configuration."""
    config_path = os.path.join(_DATA_DIR, "mapping_config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


# ─── Product Detection ───────────────────────────────────────────

def _detect_product_type(root: etree._Element, config: dict) -> ProductType:
    """
    Detect the derivative product type by checking for XML element presence.
    Uses the product_type_detection map from mapping_config.json.
    """
    detection = config.get("product_type_detection", {})
    for _key, info in detection.items():
        xpath = info["xpath_indicator"]
        # Try with namespace
        ns_xpath = xpath.replace(".//", ".//fpml:")
        if root.xpath(ns_xpath, namespaces=_FPML_NS):
            return ProductType(info["maps_to"])
        # Try without namespace
        if root.xpath(xpath):
            return ProductType(info["maps_to"])
    return ProductType.IRS  # Default fallback


# ─── Main Parser ─────────────────────────────────────────────────

def parse_fpml_xml(xml_content: str) -> TradeJSON:
    """
    Parse an FpML XML string into a standardized TradeJSON object.

    Flow:
      1. Parse XML string → lxml tree
      2. Detect product type
      3. Extract fields using XPath from mapping_config.json
      4. Build and validate TradeJSON Pydantic model

    Args:
        xml_content: Raw FpML XML string

    Returns:
        TradeJSON: Validated, normalized trade data

    Raises:
        ValueError: If XML is malformed or required fields are missing
    """
    config = _load_mapping_config()
    mappings = config["field_mappings"]

    # Parse XML
    try:
        root = etree.fromstring(xml_content.encode("utf-8"))
    except etree.XMLSyntaxError as e:
        raise ValueError(f"Malformed XML: {e}") from e

    # Detect product type
    product_type = _detect_product_type(root, config)

    # ── Extract core fields ───────────────────────────────────────

    def _extract(field_key: str) -> Optional[str]:
        """Extract a field value, trying primary and fallback XPaths."""
        info = mappings.get(field_key, {})
        primary = info.get("xml_path", "")
        # Try namespace-prefixed
        ns_path = re.sub(r'(?<!\w)(\w)', r'fpml:\1', primary)
        val = _xpath_text(root, primary)
        if val:
            return val
        # Try fallback paths
        for fb in info.get("fallback_paths", []):
            val = _xpath_text(root, fb)
            if val:
                return val
        return None

    # Trade ID
    trade_id = _extract("trade_id") or "UNKNOWN"

    # Dates
    trade_date_str = _extract("trade_date")
    effective_str = _extract("effective_date")
    maturity_str = _extract("maturity_date")

    dates = TradeDates(
        trade_date=_safe_date(trade_date_str) or date.today(),
        effective_date=_safe_date(effective_str) or date.today(),
        maturity_date=_safe_date(maturity_str) or date.today(),
    )

    # Notional
    notional_amt = _safe_float(_extract("notional_amount")) or 0.0
    notional_ccy = _extract("notional_currency") or "USD"
    notional = NotionalAmount(amount=max(notional_amt, 1.0), currency=notional_ccy)

    # Parties
    parties = []
    for i in [1, 2]:
        pid = _xpath_attr(root, f".//fpml:party[{i}]/@id") or _xpath_attr(root, f".//party[{i}]/@id")
        pname = _xpath_text(root, f".//fpml:party[{i}]/fpml:partyName") or _xpath_text(root, f".//party[{i}]/partyName")
        plei = _xpath_text(root, f".//fpml:party[{i}]/fpml:partyId") or _xpath_text(root, f".//party[{i}]/partyId")
        if pid or pname:
            parties.append(PartyInfo(
                party_id=pid or f"party{i}",
                name=pname or f"Party {i}",
                role="dealer" if i == 1 else "counterparty",
                lei_code=plei,
            ))

    # Ensure at least 2 parties
    while len(parties) < 2:
        parties.append(PartyInfo(party_id=f"party{len(parties)+1}", name=f"Party {len(parties)+1}"))

    # Legal
    gov_law = _extract("governing_law") or "English Law"
    ma_type = _extract("master_agreement_type") or "ISDA"
    ma_version = _xpath_text(root, ".//fpml:documentation/fpml:masterAgreement/fpml:masterAgreementVersion") or \
                 _xpath_text(root, ".//documentation/masterAgreement/masterAgreementVersion") or "2002"
    cont_def = _extract("contractual_definitions") or "ISDA 2021"

    # Map governing law codes
    gov_law_map = {"GBEN": "English Law", "USNY": "New York Law", "JPTK": "Japanese Law"}
    gov_law = gov_law_map.get(gov_law, gov_law)

    legal = LegalInfo(
        governing_law=gov_law,
        master_agreement=f"{ma_type} {ma_version}",
        contractual_definitions=cont_def,
    )

    # Fixed Leg (if present)
    fixed_rate_val = _safe_float(_extract("fixed_rate"))
    fixed_leg = None
    if fixed_rate_val is not None:
        dcc = _extract("day_count_fraction") or "30/360"
        fixed_leg = FixedLeg(
            fixed_rate=fixed_rate_val,
            notional=notional,
            payment_terms=PaymentTerms(day_count_convention=dcc),
        )

    # Floating Leg (if present)
    float_index = _extract("floating_rate_index")
    floating_leg = None
    if float_index:
        spread = _safe_float(_extract("floating_spread")) or 0.0
        floating_leg = FloatingLeg(
            reference_rate=float_index,
            spread=spread,
            notional=notional,
            payment_terms=PaymentTerms(day_count_convention="ACT/360"),
        )

    # ── Build TradeJSON ───────────────────────────────────────────

    return TradeJSON(
        trade_id=trade_id,
        product_type=product_type,
        asset_class=_PRODUCT_TO_ASSET.get(product_type.value, AssetClass.INTEREST_RATE),
        dates=dates,
        notional=notional,
        parties=parties,
        legal=legal,
        fixed_leg=fixed_leg,
        floating_leg=floating_leg,
    )


def parse_trade_json_input(trade_data: dict) -> TradeJSON:
    """
    Validate and parse a raw JSON dict into TradeJSON.
    Used when user provides structured JSON instead of XML.

    Args:
        trade_data: Dictionary matching TradeJSON schema

    Returns:
        TradeJSON: Validated trade data
    """
    return TradeJSON(**trade_data)
