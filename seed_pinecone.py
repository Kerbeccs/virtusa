"""
Pinecone Seeding Script — upserts templates into the Pinecone 'templates' namespace.

The 'virtusa' index uses integrated embeddings (llama-text-embed-v2),
so we only need to provide the text field — Pinecone auto-embeds it.

Run once:
  python seed_pinecone.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from config import load_config
from services.storage_service import PineconeClient, SupabaseClient


async def seed_templates_to_pinecone():
    """Fetch templates from Supabase and upsert into Pinecone templates namespace."""
    pc = PineconeClient()
    db = SupabaseClient()

    print(f"Pinecone API key loaded: {'yes' if pc.api_key else 'NO — check .env!'}")
    print(f"Index: {pc.index_name}")
    print()

    # 1. Fetch templates from Supabase
    print("Fetching templates from Supabase...")
    templates = await db.get_templates()
    print(f"  Found {len(templates)} templates")

    if not templates:
        print("  No templates in Supabase. Run 'python setup_db.py --seed' first.")
        return

    # 2. Build Pinecone records
    records = []
    for t in templates:
        # Build rich text for embedding — combines name, product, jurisdiction, content
        text = (
            f"{t.get('name', '')}. "
            f"Product type: {t.get('product_type', '')}. "
            f"Jurisdiction: {t.get('jurisdiction', '')}. "
            f"{t.get('content', '')}"
        )
        records.append({
            "_id": str(t.get("id", "")),
            "text": text,
            "product_type": t.get("product_type", ""),
            "jurisdiction": t.get("jurisdiction", ""),
            "counterparty": t.get("counterparty", ""),
            "template_name": t.get("name", ""),
        })

    print(f"  Prepared {len(records)} records for Pinecone")
    for r in records:
        print(f"    • {r['template_name']} ({r['product_type']} / {r['jurisdiction']})")

    # 3. Upsert to Pinecone
    print(f"\nUpserting to Pinecone namespace '{pc.template_ns}'...")
    success = await pc.upsert_records(pc.template_ns, records)
    if success:
        print("✅ Templates upserted successfully!")
    else:
        print("❌ Upsert failed — check logs above for errors")

    # 4. Also ensure clauses are in Pinecone
    print("\nFetching clauses from Supabase...")
    clauses = await db.get_clauses()
    print(f"  Found {len(clauses)} clauses")

    if clauses:
        clause_records = []
        for c in clauses:
            text = (
                f"{c.get('title', '')}. "
                f"Type: {c.get('clause_type', '')}. "
                f"{c.get('text', '')}"
            )
            clause_records.append({
                "_id": str(c.get("id", "")),
                "text": text,
                "clause_type": c.get("clause_type", ""),
                "jurisdiction": c.get("jurisdiction", ""),
                "title": c.get("title", ""),
                "source": c.get("source", ""),
            })

        print(f"  Upserting {len(clause_records)} clauses to namespace '{pc.clause_ns}'...")
        success = await pc.upsert_records(pc.clause_ns, clause_records)
        if success:
            print("✅ Clauses upserted successfully!")
        else:
            print("❌ Clause upsert failed")

    print("\n🎉 Seeding complete!")


if __name__ == "__main__":
    asyncio.run(seed_templates_to_pinecone())
