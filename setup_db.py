"""
Database Setup Script — creates Supabase tables and seeds initial data.

Run this ONCE to set up the database:
  python setup_db.py

TASK-ID: TCS-SETUP-001
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from backend.services.storage_service import SupabaseClient


# ─── SQL Migration ────────────────────────────────────────────────

MIGRATION_SQL = """
-- ============================================================
-- Trade Confirmation System — Database Schema
-- Run this in Supabase SQL Editor (Dashboard → SQL Editor)
-- ============================================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Templates table
CREATE TABLE IF NOT EXISTS templates (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name TEXT NOT NULL,
    product_type TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    counterparty TEXT,
    content TEXT NOT NULL DEFAULT '',
    clause_ids TEXT[] DEFAULT '{}',
    version INT DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Clauses table
CREATE TABLE IF NOT EXISTS clauses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title TEXT DEFAULT '',
    text TEXT NOT NULL,
    clause_type TEXT NOT NULL,
    jurisdiction TEXT,
    version INT DEFAULT 1,
    approval_status TEXT DEFAULT 'approved',
    source TEXT DEFAULT 'ISDA',
    regulation_ref TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Trades table
CREATE TABLE IF NOT EXISTS trades (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    trade_id TEXT NOT NULL,
    trade_json JSONB NOT NULL,
    source_xml TEXT,
    status TEXT DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Audit log
CREATE TABLE IF NOT EXISTS audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT DEFAULT '',
    details JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Clause dependencies (Knowledge Graph simulation)
CREATE TABLE IF NOT EXISTS clause_dependencies (
    clause_id UUID REFERENCES clauses(id) ON DELETE CASCADE,
    depends_on UUID REFERENCES clauses(id) ON DELETE CASCADE,
    PRIMARY KEY (clause_id, depends_on)
);

-- Regulation-clause mapping
CREATE TABLE IF NOT EXISTS regulation_clauses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    regulation_name TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    satisfied_by UUID REFERENCES clauses(id) ON DELETE CASCADE
);

-- Counterparty preferences
CREATE TABLE IF NOT EXISTS counterparty_preferences (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    counterparty TEXT NOT NULL,
    preferred_clause UUID REFERENCES clauses(id) ON DELETE CASCADE
);

-- ============================================================
-- Row Level Security (RLS) — allow anon access for dev
-- ============================================================

ALTER TABLE templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE clauses ENABLE ROW LEVEL SECURITY;
ALTER TABLE trades ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE clause_dependencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE regulation_clauses ENABLE ROW LEVEL SECURITY;
ALTER TABLE counterparty_preferences ENABLE ROW LEVEL SECURITY;

-- Allow all operations for anon role (development only)
CREATE POLICY "Allow all for anon" ON templates FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON clauses FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON trades FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON audit_log FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON clause_dependencies FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON regulation_clauses FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow all for anon" ON counterparty_preferences FOR ALL USING (true) WITH CHECK (true);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_clauses_type ON clauses(clause_type);
CREATE INDEX IF NOT EXISTS idx_clauses_jurisdiction ON clauses(jurisdiction);
CREATE INDEX IF NOT EXISTS idx_templates_product ON templates(product_type);
CREATE INDEX IF NOT EXISTS idx_templates_jurisdiction ON templates(jurisdiction);
CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
CREATE INDEX IF NOT EXISTS idx_trades_trade_id ON trades(trade_id);
"""


async def seed_clauses():
    """Seed the clauses table from seed_clauses.json."""
    db = SupabaseClient()
    data_path = os.path.join(os.path.dirname(__file__), "backend", "data", "seed_clauses.json")

    with open(data_path, "r", encoding="utf-8") as f:
        seed_data = json.load(f)

    print("Seeding clauses...")
    clauses = seed_data.get("clauses", [])
    result = await db.insert_clauses_bulk(clauses)
    print(f"  Inserted {len(result)} clauses")
    return result


async def seed_templates():
    """Seed example templates."""
    db = SupabaseClient()

    templates = [
        {
            "name": "UK IRS Confirmation — ISDA 2002",
            "product_type": "IRS",
            "jurisdiction": "English Law",
            "content": "Standard Interest Rate Swap confirmation template under English Law, ISDA 2002 Master Agreement with 2021 Definitions.",
        },
        {
            "name": "US IRS Confirmation — ISDA 2002",
            "product_type": "IRS",
            "jurisdiction": "New York Law",
            "content": "Standard Interest Rate Swap confirmation template under New York Law, ISDA 2002 Master Agreement with Dodd-Frank disclosures.",
        },
        {
            "name": "UK FX Forward Confirmation",
            "product_type": "FX_FORWARD",
            "jurisdiction": "English Law",
            "content": "FX Forward trade confirmation template under English Law with EMIR reporting clauses.",
        },
        {
            "name": "EU CDS Confirmation — ISDA 2014",
            "product_type": "CDS",
            "jurisdiction": "English Law",
            "content": "Credit Default Swap confirmation following ISDA 2014 Credit Definitions.",
        },
    ]

    print("Seeding templates...")
    for t in templates:
        await db.insert_template(t)
    print(f"  Inserted {len(templates)} templates")


def print_migration_sql():
    """Print the SQL migration for the user to run in Supabase Dashboard."""
    print("=" * 60)
    print("SUPABASE SQL MIGRATION")
    print("=" * 60)
    print()
    print("Copy the SQL below and run it in:")
    print("  Supabase Dashboard → SQL Editor → New query")
    print()
    print("-" * 60)
    print(MIGRATION_SQL)
    print("-" * 60)


if __name__ == "__main__":
    print_migration_sql()
    print()
    print("After running the SQL above in Supabase Dashboard,")
    print("run this script again with --seed to populate data:")
    print("  python setup_db.py --seed")
    print()

    if "--seed" in sys.argv:
        asyncio.run(seed_clauses())
        asyncio.run(seed_templates())
        print("✅ Seeding complete!")
