"""
Find the correct Supabase pooler for your project
"""
import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def test_pooler(host, port, password, project_ref):
    """Test a specific pooler configuration"""
    
    # For pooler, we need to use project-specific connection
    # Format: postgres.PROJECT_REF
    db_name = f"postgres.{project_ref}" if port == 6543 else "postgres"
    
    # URL encode the password
    url = f"postgresql+asyncpg://postgres.{project_ref}:{password}@{host}:{port}/{db_name}"
    
    print(f"Testing: {host}:{port}")
    
    try:
        engine = create_async_engine(url, echo=False, pool_pre_ping=True)
        
        async with engine.connect() as conn:
            # Try to query
            result = await conn.execute(text("SELECT current_database(), version()"))
            db_name, version = result.first()
            
            print(f"   ✅ SUCCESS!")
            print(f"   Database: {db_name}")
            print(f"   PostgreSQL: {version.split(',')[0]}")
            
            await engine.dispose()
            return True, url
            
    except Exception as e:
        print(f"   ❌ Failed: {type(e).__name__}")
        if "password authentication failed" in str(e):
            print(f"      (Wrong credentials)")
        elif "does not exist" in str(e):
            print(f"      (Database not found)")
        else:
            print(f"      {str(e)[:100]}")
        return False, None
    finally:
        try:
            await engine.dispose()
        except:
            pass

async def main():
    """Test all pooler options"""
    
    print("=" * 70)
    print("🔍 FINDING YOUR SUPABASE POOLER")
    print("=" * 70)
    print()
    
    password = "%40LetDBossin1"  # URL encoded password
    project_ref = "hmjllsiiqvsibsluvtgy"
    
    poolers = [
        ("aws-0-us-west-1.pooler.supabase.com", 6543),
        ("aws-0-us-east-1.pooler.supabase.com", 6543),
        ("aws-0-eu-west-1.pooler.supabase.com", 6543),
        ("aws-0-us-west-1.pooler.supabase.com", 5432),
        ("aws-0-us-east-1.pooler.supabase.com", 5432),
        ("aws-0-eu-west-1.pooler.supabase.com", 5432),
    ]
    
    working_url = None
    
    for host, port in poolers:
        success, url = await test_pooler(host, port, password, project_ref)
        if success:
            working_url = url
            break
        print()
    
    print()
    print("=" * 70)
    
    if working_url:
        print("✅ FOUND WORKING CONNECTION!")
        print("=" * 70)
        print()
        print("🎯 Update your .env file with this URL:")
        print()
        print(f"DATABASE_URL={working_url}")
        print()
        print("This URL uses IPv4 and will work with your system!")
    else:
        print("❌ NO WORKING CONNECTION FOUND")
        print("=" * 70)
        print()
        print("💡 This might mean:")
        print("   1. Your Supabase project is in a different region")
        print("   2. The password is incorrect")
        print("   3. The database doesn't exist")
        print()
        print("📝 Check your Supabase dashboard:")
        print("   Settings → Database → Connection string")
    
    print()

if __name__ == "__main__":
    asyncio.run(main())
