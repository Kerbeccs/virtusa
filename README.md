# AI-Based Trade Confirmation System

> **Automates trade confirmation creation using intelligent template retrieval, dual validation, and risk-scored document generation.**

Built for Virtusa — Use Case 1: AI/ML-Driven Trade Confirmation Automation

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Data Sources & How They're Used](#data-sources--how-theyre-used)
- [How It Works — User Flow](#how-it-works--user-flow)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Setup & Installation](#setup--installation)
- [Running the Application](#running-the-application)
- [API Reference](#api-reference)
- [Database Schema](#database-schema)
- [Key Algorithms](#key-algorithms)

---

## Overview

The system takes trade data (FpML XML or manual input) and automatically generates legal trade confirmations. It consists of two core engines:

| Engine | Role | How |
|--------|------|-----|
| **Machine 1 — Intelligent Retrieval** | Finds the right template for any trade | Relationship-based filtering + vector similarity search (Pinecone) |
| **Machine 2 — Dual Validation** | Catches errors and meaning changes | Deterministic rules + semantic comparison + weighted risk scoring |

**Key Metrics Targeted:**
- Precision ≥ 0.8
- Clause Alignment F1 ≥ 0.85
- Autofill Accuracy ≥ 95%
- Drafting time reduction: 60–80%

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│          Frontend (Vanilla HTML/CSS/JS)          │
│    White theme · Colorful typography · Inter     │
│                                                   │
│  ┌──────────┐ ┌──────────┐ ┌────────────────┐   │
│  │Dashboard │ │Trade     │ │Template/       │   │
│  │Overview  │ │Input     │ │Validation/     │   │
│  │          │ │XML/JSON/ │ │Document Views  │   │
│  │          │ │Form      │ │                │   │
│  └──────────┘ └──────────┘ └────────────────┘   │
└────────────────────┬────────────────────────────┘
                     │ REST API (fetch)
┌────────────────────▼────────────────────────────┐
│            Backend (FastAPI + Python)             │
│                                                   │
│  ┌──────────────┐   ┌─────────────────────────┐  │
│  │Parser Service│   │Retrieval Service        │  │
│  │FpML XML→JSON │   │Template matching via     │  │
│  │XPath mapping │   │graph filter + Pinecone   │  │
│  └──────┬───────┘   └────────────┬────────────┘  │
│         │                        │                │
│  ┌──────▼────────────────────────▼────────────┐  │
│  │         Validation Service                  │  │
│  │  Layer 1: Deterministic (rules)             │  │
│  │  Layer 2: Semantic (similarity)             │  │
│  │  Layer 3: Risk Scoring (weighted formula)   │  │
│  └──────┬──────────────────────────────────────┘  │
│         │                                         │
│  ┌──────▼──────────────────────────────────────┐  │
│  │         Generation Service                  │  │
│  │  Jinja2 template assembly + field autofill  │  │
│  └─────────────────────────────────────────────┘  │
│                                                   │
│  ┌─────────────────────────────────────────────┐  │
│  │         Storage Service                     │  │
│  │  Supabase (PostgreSQL) · Pinecone (Vector)  │  │
│  └─────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────┘
```

---

## Data Sources & How They're Used

### 1. FpML 5.12 XSD Documentation
- **Role:** Design-time reference for field mapping
- **Source:** [FpML Schema Documentation](https://www.fpml.org/spec/fpml-5-12-4-rec-1/html/confirmation/schemaDocumentation/schemas/fpml-main-5-12_xsd/schema-overview.html)
- **How fetched:** Downloaded HTML schema docs; extracted XPath patterns for 20 core trade fields
- **Where used:** `backend/data/mapping_config.json` — maps FpML XML paths to our JSON structure
- **Preprocessing:** Manual analysis of XSD → XPath extraction → fallback path identification per product type

### 2. schema.json (FpML JSON Schema)
- **Role:** Runtime JSON validation reference
- **Source:** [GarryWright/fpml schema.json](https://github.com/GarryWright/fpml/blob/master/schema.json)
- **How fetched:** Read via GitHub raw URL during design phase
- **Where used:** Informed the `TradeJSON` Pydantic model structure in `backend/models/trade.py`
- **Preprocessing:** Schema analyzed → mapped node relationships → simplified to 20 core fields

### 3. fpml-toolkit2 Repository
- **Role:** Reference implementation for parsing logic
- **Source:** [slachiewicz/fpml-toolkit2](https://github.com/slachiewicz/fpml-toolkit2)
- **How fetched:** Repository analyzed for `Convert.java` and `Validate.java` patterns
- **Where used:** Guided the design of `parser_service.py` (XPath + namespace handling approach)
- **Preprocessing:** Java patterns translated to Python using `lxml` library

### 4. ISDA Documents (Legal Clause Library)
- **Role:** Source of approved legal clauses for confirmations
- **Sources:**
  - [ISDA 2021 Definitions Templates](https://www.fpml.org/spec/fpml-5-12-4-rec-1/html/confirmation/schemaDocumentation/schemas/fpml-main-5-12_xsd/schema-overview.html)
  - [ISDA Master Regulatory Disclosure Letter](https://www.isda.org/a/KcigE/ISDA-2021-Definitions-Consolidated-Confirmation-Templates-COLOUR-CODED.pdf)
  - [ISDA General Disclosure Statement](https://www.isda.org/a/paEDE/redline-general-11912.pdf)
- **How fetched:** PDF content analyzed; key clauses extracted and categorized
- **Where used:** `backend/data/seed_clauses.json` → seeded into Supabase `clauses` table and Pinecone `clauses` namespace
- **Preprocessing:**
  1. Extracted clause text from ISDA standards
  2. Categorized by type: payment, termination, default, collateral, regulatory, legal, representation, disclosure
  3. Linked to jurisdictions and regulations
  4. Generated vector embeddings via Pinecone's `llama-text-embed-v2`

### 5. Synthetic Training Data (HuggingFace)
- **Role:** Future NER model training data
- **Sources:**
  - [SynFinTabs](https://huggingface.co/papers/2412.04262) — Synthetic Financial Tables
  - [Gretel AI Synthetic PII Finance](https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual)
- **How used:** Referenced for future NER model training pipeline (not used in current MVP)

### 6. FpML Coding Schemes
- **Role:** Reference data for CDM field values
- **Source:** [FINOS CDM Coding Schemes](https://github.com/finos/rune-dsl/issues/879)
- **How used:** Informed product type and currency code validation rules

---

## How It Works — User Flow

### What the User Inputs

The user can provide trade data in **three ways:**

| Input Method | Format | How |
|---|---|---|
| **XML Upload** | FpML 5.12 XML | Drag & drop or paste XML content |
| **JSON Input** | Structured JSON | Paste JSON matching TradeJSON schema |
| **Form Entry** | Web form | Fill in fields manually (trade ID, product, notional, dates, parties, etc.) |

### What the System Does

```
1. PARSE — Convert input to standardized Trade JSON
   ├── XML → lxml XPath extraction → TradeJSON
   ├── JSON → Pydantic validation → TradeJSON
   └── Form → Field assembly → TradeJSON

2. RETRIEVE — Find matching templates + clauses
   ├── Filter by product_type + jurisdiction (Supabase)
   ├── Vector similarity search (Pinecone)
   ├── Merge & rank by combined score
   └── Resolve clause dependencies

3. VALIDATE — Run dual validation engine
   ├── Layer 1: Deterministic (field, format, logic, regulatory checks)
   ├── Layer 2: Semantic (clause similarity comparison)
   └── Layer 3: Risk scoring (economic + legal + regulatory + counterparty)

4. GENERATE — Assemble confirmation document
   ├── Jinja2 template with trade data autofill
   ├── Selected clauses injected at correct positions
   ├── Risk annotations on flagged sections
   └── Output as HTML with draft watermark
```

### What the User Gets

- **Parsed trade details** in clean JSON format
- **Matched templates** with relevance scores and match reasons
- **Validation report** with:
  - Deterministic check results (pass/fail per rule)
  - Semantic deviations with similarity scores
  - Overall risk score (0-100) with recommendations
- **Confirmation document** preview with:
  - Trade details, economic terms, counterparties
  - Risk-annotated clauses (color-coded)
  - Validation summary
  - Signature blocks
- **HTML export** for download

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend** | FastAPI (Python 3.11+) | REST API framework |
| **XML Parsing** | lxml | FpML XML parsing with XPath |
| **Data Validation** | Pydantic v2 | Schema validation for trade data |
| **Relational DB** | Supabase (PostgreSQL) | Templates, clauses, trades, audit log |
| **Vector DB** | Pinecone (llama-text-embed-v2) | Clause/template embeddings for similarity search |
| **Templating** | Jinja2 | Confirmation document assembly |
| **HTTP Client** | httpx | Async Supabase REST API calls |
| **Frontend** | Vanilla HTML/CSS/JS | Single-page application |
| **Fonts** | Inter, JetBrains Mono | Typography (Google Fonts) |
| **Design** | Custom CSS | White theme, colorful text accents |

---

## Project Structure

```
virtusa/
├── backend/
│   ├── main.py                        # FastAPI entry point
│   ├── config.py                      # App configuration
│   ├── requirements.txt               # Python dependencies
│   ├── models/
│   │   ├── trade.py                   # TradeJSON, PartyInfo, NotionalAmount
│   │   ├── template.py               # Clause, Template, RankedTemplate
│   │   └── validation.py             # DeterministicCheck, RiskBreakdown
│   ├── services/
│   │   ├── parser_service.py          # FpML XML → JSON converter
│   │   ├── storage_service.py         # Supabase + Pinecone clients
│   │   ├── retrieval_service.py       # Template/clause retrieval engine
│   │   ├── validation_service.py      # Dual validation + risk scoring
│   │   └── generation_service.py      # Document assembly (Jinja2)
│   ├── routers/
│   │   ├── trades.py                  # Trade upload/list/get endpoints
│   │   ├── templates.py               # Template retrieval + CRUD
│   │   ├── validation.py              # Validation endpoints
│   │   └── generation.py              # Document generation endpoints
│   ├── data/
│   │   ├── mapping_config.json        # FpML XPath → JSON mappings (20 fields)
│   │   ├── seed_clauses.json          # 24 ISDA clauses + dependencies
│   │   └── sample_trades/
│   │       └── irs_sample.xml         # Sample FpML 5.12 IRS trade
│   └── templates/                     # Jinja2 templates (inline in generation_service)
├── frontend/
│   ├── index.html                     # SPA shell with 5 pages
│   ├── css/styles.css                 # Design system (white + colorful)
│   └── js/
│       ├── api.js                     # Backend API client
│       ├── app.js                     # SPA router + global state
│       ├── dashboard.js               # Dashboard stats + recent trades
│       ├── tradeInput.js              # XML/JSON/form trade input
│       ├── templateView.js            # Template retrieval results
│       ├── validationView.js          # Validation results + risk display
│       └── documentPreview.js         # Document preview + export
├── setup_db.py                        # Database migration + seeding script
├── .env.example                       # Environment variables template
└── README.md                          # This file
```

---

## Setup & Installation

### Prerequisites
- Python 3.11+
- pip
- A Supabase project (free tier works)
- A Pinecone account (free tier works)

### 1. Install Python Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy the template
cp .env.example .env

# Edit with your credentials
# SUPABASE_URL=https://your-project.supabase.co
# SUPABASE_ANON_KEY=your_key
# PINECONE_API_KEY=your_key
```

### 3. Set Up Database

Run the SQL migration in Supabase Dashboard:

1. Go to [Supabase Dashboard](https://supabase.com/dashboard) → Your Project → SQL Editor
2. Run the SQL from `setup_db.py` (it prints the SQL when you run it):
   ```bash
   python setup_db.py
   ```
3. Copy the printed SQL and execute it in Supabase

### 4. Seed Data

After creating tables:

```bash
python setup_db.py --seed
```

This populates:
- 24 ISDA clauses (from `seed_clauses.json`)
- 4 sample templates
- Clause dependency relationships
- Jurisdiction-regulation mappings

Pinecone `clauses` namespace is already seeded with 15 clause embeddings.

---

## Running the Application

### Start Backend

```bash
cd backend
python main.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --reload --port 8000
```

API docs available at: http://localhost:8000/docs

### Start Frontend

```bash
cd frontend
python -m http.server 3000
```

Open browser: http://localhost:3000

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/health` | GET | Health check |
| `/api/config` | GET | App configuration |
| `/api/trades/upload` | POST | Upload trade (XML file or JSON) |
| `/api/trades/parse-preview` | POST | Parse without storing |
| `/api/trades/` | GET | List all trades |
| `/api/trades/{id}` | GET | Get specific trade |
| `/api/templates/retrieve` | POST | Find matching templates |
| `/api/templates/retrieve-clauses` | POST | Find clauses for a trade |
| `/api/templates/` | GET/POST | List/create templates |
| `/api/templates/clauses` | GET/POST | List/create clauses |
| `/api/validation/run` | POST | Full dual validation |
| `/api/validation/deterministic` | POST | Deterministic only |
| `/api/validation/semantic` | POST | Semantic only |
| `/api/generation/preview` | POST | Generate HTML preview |
| `/api/generation/export` | POST | Export as JSON |

---

## Database Schema

### Supabase (PostgreSQL)

| Table | Purpose |
|---|---|
| `templates` | Confirmation templates (name, product_type, jurisdiction, content) |
| `clauses` | Legal clause library (text, type, jurisdiction, source, regulation_ref) |
| `trades` | Processed trades (trade_id, trade_json, status) |
| `audit_log` | All system actions for compliance trail |
| `clause_dependencies` | Which clauses require other clauses (graph edges) |
| `regulation_clauses` | Which clauses satisfy which regulations per jurisdiction |
| `counterparty_preferences` | Which clauses a counterparty prefers |

### Pinecone (Vector DB)

| Index | Namespace | Content |
|---|---|---|
| `virtusa` | `clauses` | 15 clause embeddings (llama-text-embed-v2, 1024d) |
| `virtusa` | `templates` | Template content embeddings (future) |

---

## Key Algorithms

### Risk Scoring Formula

```
base_score = economic_impact + legal_impact + regulatory_impact
final_score = base_score × counterparty_multiplier

Components:
  economic_impact:  Missing fields (+15), format errors (+10), logic errors (+25)
  legal_impact:     Termination/default clause deviation (+30), payment/collateral (+20)
  regulatory_impact: Missing regulatory clause (+30)
  counterparty_multiplier: ×1.5 for high-risk counterparties

Risk Levels:
  0-20   → LOW      → Auto-approve
  21-50  → MEDIUM   → Recommend review
  51-80  → HIGH     → Require review
  81+    → CRITICAL → Block + escalate
```

### Semantic Similarity Thresholds

```
≥ 0.85  → No deviation (clauses are semantically equivalent)
0.70–0.85 → Warning (minor wording change, flag for review)
< 0.70  → High Risk (significant meaning change, possible legal impact)
```

---

## Iterations (Three-Phase Roadmap)

| Iteration | Feature | Status |
|---|---|---|
| **1 — Template Reuse** | Semantic search for templates, centralized repository | ✅ Built |
| **2 — Difference Highlighting** | Deterministic + semantic validation, risk scoring | ✅ Built |
| **3 — Pre-Populated Generation** | Auto-populated templates with validated output | ✅ Built |

---

## SOLID Principles Applied

| Principle | How Applied |
|---|---|
| **Single Responsibility** | Each service handles one domain (parser, validation, retrieval, generation) |
| **Open/Closed** | New product types added via `mapping_config.json` without code changes |
| **Liskov Substitution** | All services follow consistent input/output contracts |
| **Interface Segregation** | Supabase and Pinecone clients are separate, not forced into one interface |
| **Dependency Inversion** | Services depend on abstractions (storage_service), not concrete DB implementations |

---

*Built with ◆ for Virtusa — Trade Confirmation Automation*
