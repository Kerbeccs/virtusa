"""
Generation Service — Document assembly and rendering.

Combines selected template + clauses + trade data into a final
confirmation document using Jinja2 templating.

TASK-ID: TCS-SVC-005
"""
from __future__ import annotations
import os
from datetime import datetime
from typing import Optional

from jinja2 import Environment, FileSystemLoader, BaseLoader

from models.trade import TradeJSON
from models.template import Template, Clause
from models.validation import DeviationReport, RiskLevel


# ─── Template Directory ───────────────────────────────────────────

_TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")


# ─── Base Confirmation Template (inline fallback) ─────────────────

_INLINE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Trade Confirmation — {{ trade.trade_id }}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Inter', sans-serif; color: #1a1a2e; background: #fff; padding: 40px; max-width: 900px; margin: 0 auto; line-height: 1.6; }
        .header { border-bottom: 3px solid #0d9488; padding-bottom: 20px; margin-bottom: 30px; }
        .header h1 { font-size: 24px; color: #0d9488; font-weight: 700; }
        .header .subtitle { color: #64748b; font-size: 14px; margin-top: 4px; }
        .watermark { position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%) rotate(-45deg); font-size: 100px; color: rgba(220, 38, 38, 0.06); font-weight: 700; pointer-events: none; z-index: -1; }
        .section { margin-bottom: 28px; }
        .section-title { font-size: 14px; font-weight: 600; color: #0d9488; text-transform: uppercase; letter-spacing: 1.5px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin-bottom: 14px; }
        table { width: 100%; border-collapse: collapse; }
        table td { padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 14px; }
        table td:first-child { font-weight: 500; color: #475569; width: 220px; }
        table td:last-child { color: #1e293b; }
        .clause { margin-bottom: 16px; padding: 14px 18px; border-left: 3px solid #e2e8f0; background: #fafbfc; border-radius: 0 6px 6px 0; font-size: 13px; }
        .clause-title { font-weight: 600; color: #334155; margin-bottom: 4px; font-size: 13px; }
        .clause.risk-high { border-left-color: #dc2626; background: #fef2f2; }
        .clause.risk-medium { border-left-color: #f59e0b; background: #fffbeb; }
        .risk-badge { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight: 600; }
        .risk-low { background: #dcfce7; color: #166534; }
        .risk-medium { background: #fef3c7; color: #92400e; }
        .risk-high { background: #fee2e2; color: #991b1b; }
        .risk-critical { background: #581c87; color: #fff; }
        .footer { margin-top: 40px; padding-top: 20px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #94a3b8; }
        .signature-block { display: flex; justify-content: space-between; margin-top: 50px; }
        .signature-line { width: 45%; border-top: 1px solid #1a1a2e; padding-top: 8px; font-size: 13px; }
    </style>
</head>
<body>
    {% if is_draft %}<div class="watermark">DRAFT</div>{% endif %}

    <div class="header">
        <h1>TRADE CONFIRMATION</h1>
        <div class="subtitle">{{ trade.product_type.value }} | {{ trade.trade_id }} | Generated {{ generated_at }}</div>
    </div>

    <!-- TRADE DETAILS -->
    <div class="section">
        <div class="section-title">Trade Details</div>
        <table>
            <tr><td>Trade ID</td><td>{{ trade.trade_id }}</td></tr>
            <tr><td>Product Type</td><td>{{ trade.product_type.value }}</td></tr>
            <tr><td>Asset Class</td><td>{{ trade.asset_class.value }}</td></tr>
            <tr><td>Trade Date</td><td>{{ trade.dates.trade_date }}</td></tr>
            <tr><td>Effective Date</td><td>{{ trade.dates.effective_date }}</td></tr>
            <tr><td>Maturity Date</td><td>{{ trade.dates.maturity_date }}</td></tr>
        </table>
    </div>

    <!-- ECONOMIC TERMS -->
    <div class="section">
        <div class="section-title">Economic Terms</div>
        <table>
            <tr><td>Notional Amount</td><td>{{ "{:,.2f}".format(trade.notional.amount) }} {{ trade.notional.currency }}</td></tr>
            {% if trade.fixed_leg %}
            <tr><td>Fixed Rate</td><td>{{ "%.4f" | format(trade.fixed_leg.fixed_rate * 100) }}%</td></tr>
            <tr><td>Fixed Leg Day Count</td><td>{{ trade.fixed_leg.payment_terms.day_count_convention }}</td></tr>
            {% endif %}
            {% if trade.floating_leg %}
            <tr><td>Floating Rate Index</td><td>{{ trade.floating_leg.reference_rate }}</td></tr>
            <tr><td>Spread</td><td>{{ "%.4f" | format(trade.floating_leg.spread * 100) }}%</td></tr>
            <tr><td>Floating Leg Day Count</td><td>{{ trade.floating_leg.payment_terms.day_count_convention }}</td></tr>
            {% endif %}
        </table>
    </div>

    <!-- COUNTERPARTIES -->
    <div class="section">
        <div class="section-title">Counterparties</div>
        <table>
            {% for party in trade.parties %}
            <tr><td>{{ party.role | title }}</td><td>{{ party.name }}{% if party.lei_code %} (LEI: {{ party.lei_code }}){% endif %}</td></tr>
            {% endfor %}
        </table>
    </div>

    <!-- LEGAL TERMS -->
    <div class="section">
        <div class="section-title">Documentation</div>
        <table>
            <tr><td>Governing Law</td><td>{{ trade.legal.governing_law }}</td></tr>
            <tr><td>Master Agreement</td><td>{{ trade.legal.master_agreement }}</td></tr>
            <tr><td>Definitions</td><td>{{ trade.legal.contractual_definitions }}</td></tr>
        </table>
    </div>

    <!-- CLAUSES -->
    {% if clauses %}
    <div class="section">
        <div class="section-title">Applicable Clauses</div>
        {% for clause in clauses %}
        <div class="clause {% if clause.risk_class %}risk-{{ clause.risk_class }}{% endif %}">
            <div class="clause-title">{{ clause.title }}
                {% if clause.risk_class %}
                <span class="risk-badge risk-{{ clause.risk_class }}">{{ clause.risk_class | upper }}</span>
                {% endif %}
            </div>
            {{ clause.text }}
        </div>
        {% endfor %}
    </div>
    {% endif %}

    <!-- VALIDATION SUMMARY -->
    {% if validation %}
    <div class="section">
        <div class="section-title">Validation Summary</div>
        <table>
            <tr><td>Overall Status</td><td><span class="risk-badge risk-{{ validation.risk.risk_level.value }}">{{ validation.overall_status.value | upper }}</span></td></tr>
            <tr><td>Risk Score</td><td>{{ validation.risk.final_score }} / 100 ({{ validation.risk.risk_level.value | title }})</td></tr>
            <tr><td>Deterministic Checks</td><td>{{ validation.deterministic.passed_checks }} / {{ validation.deterministic.total_checks }} passed</td></tr>
            <tr><td>Semantic Deviations</td><td>{{ validation.semantic.deviations_found }} found ({{ validation.semantic.high_risk_count }} high-risk)</td></tr>
            <tr><td>Recommendation</td><td>{{ validation.risk.recommendation }}</td></tr>
        </table>
    </div>
    {% endif %}

    <!-- SIGNATURES -->
    <div class="signature-block">
        <div class="signature-line">
            <strong>{{ trade.parties[0].name }}</strong><br>
            Authorized Signatory<br>
            Date: _______________
        </div>
        <div class="signature-line">
            <strong>{{ trade.parties[1].name }}</strong><br>
            Authorized Signatory<br>
            Date: _______________
        </div>
    </div>

    <div class="footer">
        <p>This confirmation is subject to the {{ trade.legal.master_agreement }} Master Agreement between the parties.</p>
        <p>Generated by Trade Confirmation System v1.0.0 on {{ generated_at }}</p>
    </div>
</body>
</html>
"""


# ─── Document Assembly ────────────────────────────────────────────

def generate_confirmation_html(
    trade: TradeJSON,
    clauses: list[Clause] = None,
    validation: Optional[DeviationReport] = None,
    is_draft: bool = True,
) -> str:
    """
    Assemble a complete trade confirmation document in HTML.

    Args:
        trade: Standardized trade data
        clauses: Selected clauses to include
        validation: Validation report (if available)
        is_draft: Whether to show DRAFT watermark

    Returns:
        Rendered HTML string
    """
    # Prepare clause data with risk annotations
    clause_data = []
    if clauses:
        for c in clauses:
            risk_class = ""
            if validation:
                # Check if any semantic deviation matches this clause type
                for dev in validation.semantic.deviations:
                    if dev.clause_type == c.clause_type.value if hasattr(c.clause_type, 'value') else c.clause_type:
                        if dev.is_high_risk:
                            risk_class = "high"
                        elif dev.is_deviation:
                            risk_class = "medium"

            clause_data.append({
                "title": c.title or c.clause_type.value.replace("_", " ").title() if hasattr(c.clause_type, 'value') else str(c.clause_type),
                "text": c.text,
                "risk_class": risk_class,
            })

    # Render template
    env = Environment(loader=BaseLoader(), autoescape=True)
    template = env.from_string(_INLINE_TEMPLATE)

    return template.render(
        trade=trade,
        clauses=clause_data,
        validation=validation,
        is_draft=is_draft,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


def generate_confirmation_json(
    trade: TradeJSON,
    clauses: list[Clause] = None,
    validation: Optional[DeviationReport] = None,
) -> dict:
    """
    Generate a structured JSON representation of the confirmation.
    Useful for API responses and further processing.
    """
    return {
        "trade": trade.model_dump(mode="json"),
        "clauses": [c.model_dump(mode="json") for c in (clauses or [])],
        "validation": validation.model_dump(mode="json") if validation else None,
        "generated_at": datetime.now().isoformat(),
        "version": "1.0.0",
    }
