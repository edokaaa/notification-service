"""
Check what models are registered with SQLAlchemy Base
"""
from app.database import Base
from app.models import Template, DeliveryLog, UserPreference

def check_models():
    """Check what models are registered"""
    print("Checking SQLAlchemy models...")
    
    print(f"Base metadata tables: {list(Base.metadata.tables.keys())}")
    
    for table_name, table in Base.metadata.tables.items():
        print(f"\nTable: {table_name}")
        print(f"  Columns: {[col.name for col in table.columns]}")
        print(f"  Model class: {table.entity_namespace}")

if __name__ == "__main__":
    check_models()