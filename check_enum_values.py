#!/usr/bin/env python3
"""Check what enum values are in the database."""

import asyncio
from app.database import AsyncSessionLocal
from sqlalchemy import text

async def check_enum_values():
    """Check what enum values exist in the database."""
    try:
        async with AsyncSessionLocal() as session:
            # Check channel enum values
            result = await session.execute(text("SELECT unnest(enum_range(NULL::channelenum))"))
            channel_values = [row[0] for row in result.fetchall()]
            print(f"Channel enum values in DB: {channel_values}")
            
            # Check status enum values
            result = await session.execute(text("SELECT unnest(enum_range(NULL::statusenum))"))
            status_values = [row[0] for row in result.fetchall()]
            print(f"Status enum values in DB: {status_values}")
            
    except Exception as e:
        print(f"Error checking enum values: {e}")

if __name__ == "__main__":
    asyncio.run(check_enum_values())