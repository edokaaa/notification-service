#!/usr/bin/env python3
"""Test direct connection to Supabase."""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

# Connection string
DATABASE_URL = "postgresql+psycopg://postgres:%40LetDBossin1@db.hmjllsiiqvsibsluvtgy.supabase.co:5432/postgres"

async def test():
    print("Creating engine...")
    engine = create_async_engine(DATABASE_URL, echo=True)
    
    print("Testing connection...")
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text("SELECT 1"))
            print(f"✅ Connection successful! Result: {result.scalar()}")
            
            # List tables
            result = await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))
            tables = [row[0] for row in result]
            print(f"✅ Tables: {tables}")
            
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(test())
