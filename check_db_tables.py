"""
Check what tables exist in the database
"""
import asyncio
import sys
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from app.config import settings

async def check_tables():
    """Check what tables exist in the database"""
    print("Checking database tables...")
    
    try:
        engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_size=1,
            max_overflow=0,
        )
        
        async with engine.connect() as conn:
            # Check tables
            result = await conn.execute(text("""
                SELECT tablename 
                FROM pg_tables 
                WHERE schemaname = 'public' 
                ORDER BY tablename
            """))
            tables = [row[0] for row in result]
            
            print(f"Tables found: {tables}")
            
            # Check enum types
            result = await conn.execute(text("""
                SELECT typname 
                FROM pg_type 
                WHERE typtype = 'e' 
                ORDER BY typname
            """))
            enums = [row[0] for row in result]
            
            print(f"Enum types found: {enums}")
            
            # Check alembic version table
            result = await conn.execute(text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = 'alembic_version'
                )
            """))
            has_alembic = result.scalar()
            print(f"Has alembic_version table: {has_alembic}")
            
        await engine.dispose()
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def main():
    """Main function with Windows event loop fix"""
    import sys
    if sys.platform == "win32":
        import selectors
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    return asyncio.run(check_tables())

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)