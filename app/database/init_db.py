#!/usr/bin/env python3
"""
Database initialization script that creates all required tables
"""
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import os
import sys
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from app.config import settings

def get_db_url():
    """Convert asyncpg URL to psycopg2 format if needed"""
    return settings.database_url.replace('postgresql+asyncpg://', 'postgresql://')

def create_database_tables():
    """Create all required database tables"""
    try:
        # Connect to database
        conn = psycopg2.connect(get_db_url())
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
        
        print("🔧 Creating database tables...")
        
        # Create chat_history table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id SERIAL PRIMARY KEY,
                user_id VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                response TEXT NOT NULL,
                intent VARCHAR(100),
                confidence FLOAT,
                session_id VARCHAR(255),
                metadata JSONB,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Create indexes for chat_history
        cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_user_id ON chat_history (user_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_timestamp ON chat_history (timestamp);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_session_id ON chat_history (session_id);")
        
        # Create user_sessions table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                id SERIAL PRIMARY KEY,
                user_id VARCHAR(255) NOT NULL,
                session_id VARCHAR(255) UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Create indexes for user_sessions
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON user_sessions (user_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_session_id ON user_sessions (session_id);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_sessions_last_activity ON user_sessions (last_activity);")
        
        # Create products table (from SQLAlchemy model)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255),
                description TEXT,
                price FLOAT,
                category VARCHAR(255),
                sku VARCHAR(255) UNIQUE,
                status VARCHAR(50) DEFAULT 'publish',
                stock_status VARCHAR(50) DEFAULT 'instock',
                image VARCHAR(500),
                images JSONB,
                url VARCHAR(500),
                slug VARCHAR(255),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Create indexes for products
        cur.execute("CREATE INDEX IF NOT EXISTS idx_products_name ON products (name);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_products_sku ON products (sku);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);")
        
        conn.commit()
        cur.close()
        conn.close()
        
        print("✅ Database tables created successfully!")
        return True
        
    except Exception as e:
        print(f"❌ Error creating database tables: {e}")
        return False

def verify_tables():
    """Verify that all tables were created successfully"""
    try:
        conn = psycopg2.connect(get_db_url())
        cur = conn.cursor()
        
        # Get list of tables
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            ORDER BY table_name;
        """)
        
        tables = [row[0] for row in cur.fetchall()]
        
        print(f"📋 Created tables: {tables}")
        
        cur.close()
        conn.close()
        return True
        
    except Exception as e:
        print(f"❌ Error verifying tables: {e}")
        return False

if __name__ == "__main__":
    print("🚀 Initializing database...")
    
    if create_database_tables():
        verify_tables()
        print("✅ Database initialization completed!")
    else:
        print("❌ Database initialization failed!")
        sys.exit(1)