#!/usr/bin/env python3
"""Test database connection and setup."""

import asyncio
from app.database import AsyncSessionLocal, init_db, check_db_health
from app.config import settings

async def test_db_connection():
    """Test database connection."""
    print(f"Testing database connection to: {settings.database_url}")
    
    try:
        # Test basic connection
        from sqlalchemy import text
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            print(f"✅ Database connection successful: {row}")
            
        # Test health check
        health = await check_db_health()
        print(f"✅ Database health check: {health}")
        
        # Initialize tables
        print("🔧 Initializing database tables...")
        await init_db()
        print("✅ Database tables initialized")
        
        return True
        
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False

if __name__ == "__main__":
    success = asyncio.run(test_db_connection())
    if success:
        print("🎉 Database is ready!")
    else:
        print("❌ Database setup failed!")