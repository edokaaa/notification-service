#!/usr/bin/env python3
"""
Test Supabase database connection and verify schema.
Usage: python test_supabase_connection.py
"""

import asyncio
import sys
from sqlalchemy import text
from app.database import engine, check_db_health
from app.config import settings

async def test_connection():
    """Test database connection and schema."""
    print("=" * 80)
    print("SUPABASE DATABASE CONNECTION TEST")
    print("=" * 80)
    print()
    
    # Test 1: Health Check
    print("Test 1: Database Health Check")
    print("-" * 80)
    try:
        is_healthy = await check_db_health()
        if is_healthy:
            print("✅ Database connection: HEALTHY")
        else:
            print("❌ Database connection: UNHEALTHY")
            return False
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False
    print()
    
    # Test 2: List Tables
    print("Test 2: List Tables")
    print("-" * 80)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            )
            tables = [row[0] for row in result]
            
            if tables:
                print(f"✅ Found {len(tables)} tables:")
                for table in tables:
                    print(f"   - {table}")
            else:
                print("❌ No tables found")
                return False
    except Exception as e:
        print(f"❌ Failed to list tables: {e}")
        return False
    print()
    
    # Test 3: Check Templates
    print("Test 3: Check Templates")
    print("-" * 80)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT template_id, channel, is_active FROM templates ORDER BY template_id")
            )
            templates = list(result)
            
            if templates:
                print(f"✅ Found {len(templates)} templates:")
                for template_id, channel, is_active in templates:
                    status = "✓" if is_active else "✗"
                    print(f"   {status} {template_id} ({channel})")
            else:
                print("⚠️  No templates found (this is okay for a fresh setup)")
    except Exception as e:
        print(f"❌ Failed to query templates: {e}")
        return False
    print()
    
    # Test 4: Check Delivery Logs
    print("Test 4: Check Delivery Logs")
    print("-" * 80)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT COUNT(*) FROM delivery_logs")
            )
            count = result.scalar()
            print(f"✅ Delivery logs table accessible")
            print(f"   Total logs: {count}")
    except Exception as e:
        print(f"❌ Failed to query delivery_logs: {e}")
        return False
    print()
    
    # Test 5: Check User Preferences
    print("Test 5: Check User Preferences")
    print("-" * 80)
    try:
        async with engine.begin() as conn:
            result = await conn.execute(
                text("SELECT COUNT(*) FROM user_preferences")
            )
            count = result.scalar()
            print(f"✅ User preferences table accessible")
            print(f"   Total preferences: {count}")
    except Exception as e:
        print(f"❌ Failed to query user_preferences: {e}")
        return False
    print()
    
    # Test 6: Test Insert and Delete
    print("Test 6: Test Write Operations")
    print("-" * 80)
    try:
        test_user_id = "550e8400-e29b-41d4-a716-446655440000"
        
        async with engine.begin() as conn:
            # Insert test preference
            await conn.execute(
                text("""
                    INSERT INTO user_preferences (user_id, email_enabled, push_enabled)
                    VALUES (:user_id, true, true)
                    ON CONFLICT (user_id) DO UPDATE 
                    SET email_enabled = true, push_enabled = true
                """),
                {"user_id": test_user_id}
            )
            
            # Verify insert
            result = await conn.execute(
                text("SELECT email_enabled, push_enabled FROM user_preferences WHERE user_id = :user_id"),
                {"user_id": test_user_id}
            )
            row = result.first()
            
            if row:
                print(f"✅ Write operations successful")
                print(f"   Test user preferences: email={row[0]}, push={row[1]}")
            else:
                print("❌ Failed to verify write operation")
                return False
    except Exception as e:
        print(f"❌ Write operation failed: {e}")
        return False
    print()
    
    # Summary
    print("=" * 80)
    print("✅ ALL TESTS PASSED")
    print("=" * 80)
    print()
    print("Database Configuration:")
    print(f"  URL: {settings.database_url.split('@')[1] if '@' in settings.database_url else 'hidden'}")
    print(f"  Pool Size: {settings.db_pool_size}")
    print(f"  Max Overflow: {settings.db_max_overflow}")
    print()
    print("Next Steps:")
    print("1. Start the API server: uvicorn app.main:app --reload")
    print("2. Generate JWT token: python generate_test_jwt.py")
    print("3. Test API: curl http://localhost:8000/health")
    print("4. Open Swagger UI: http://localhost:8000/docs")
    print()
    
    return True

async def main():
    """Main function."""
    try:
        success = await test_connection()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        # Close database connections
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
