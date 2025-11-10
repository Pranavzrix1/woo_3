#!/bin/bash
set -e

echo "🚀 Starting AI Product Search Application..."

# Wait for services
echo "⏳ Waiting for services to be ready..."
python wait-for-services.py

if [ $? -eq 0 ]; then
    echo "✅ All services ready!"
    
    # Initialize database tables
    echo "🔧 Initializing database tables..."
    python app/database/init_db.py
    
    if [ $? -eq 0 ]; then
        echo "✅ Database initialized! Starting application..."
        exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    else
        echo "❌ Database initialization failed. Exiting..."
        exit 1
    fi
else
    echo "❌ Services not ready. Exiting..."
    exit 1
fi