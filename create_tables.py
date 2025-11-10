#!/usr/bin/env python3
"""
Create database tables
"""
import asyncio
from sqlalchemy import create_engine
from app.models.product import Base
from app.config import settings

def create_tables():
    """Create all database tables"""
    # Create synchronous engine for table creation
    engine = create_engine(settings.database_url)
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    print("✅ Tables created successfully!")
    
    # Show created tables
    from sqlalchemy import inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    print(f"\n📋 Created tables: {tables}")
    
    for table in tables:
        columns = inspector.get_columns(table)
        print(f"\n🔧 {table} columns:")
        for col in columns:
            print(f"   - {col['name']}: {col['type']}")

if __name__ == "__main__":
    create_tables()