#!/bin/bash

# Refresh All Tenants Script
echo "🔄 Refreshing all tenants..."

# Get all registered tenants from database
TENANTS=$(docker exec $(docker ps -q --filter "name=postgres") psql -U postgres -d aiproducts -t -c "SELECT site_url FROM tenants WHERE status = 'active';")

# Loop through each tenant and refresh
for tenant in $TENANTS; do
    # Remove whitespace
    tenant=$(echo "$tenant" | xargs)
    
    if [ ! -z "$tenant" ]; then
        echo "🔄 Refreshing tenant: $tenant"
        
        # Refresh products, categories, and coupons
        curl -X POST "http://localhost:8000/api/products/refresh-all?site_url=$tenant" \
             -H "Content-Type: application/json" \
             --max-time 300 \
             --silent --show-error
        
        echo "✅ Completed: $tenant"
        echo ""
    fi
done

echo "🎉 All tenants refreshed!"