# Multi-Tenant Architecture: Elasticsearch & PostgreSQL

## Overview
The system uses a **hybrid multi-tenancy approach** combining index-based isolation in Elasticsearch with row-level isolation in PostgreSQL.

## Elasticsearch Multi-Tenancy

### Index-Based Isolation
Each tenant gets completely separate Elasticsearch indexes:

```python
# Tenant: wobot.gamer.gd
tenant_id = "wobot_gamer_gd"
indexes = {
    "products": "wobot_gamer_gd_products",
    "coupons": "wobot_gamer_gd_coupons", 
    "categories": "wobot_gamer_gd_categories"
}

# Tenant: fashion.boutique.com  
tenant_id = "fashion_boutique_com"
indexes = {
    "products": "fashion_boutique_com_products",
    "coupons": "fashion_boutique_com_coupons",
    "categories": "fashion_boutique_com_categories"
}
```

### How It Works

1. **Tenant ID Generation**:
```python
def extract_tenant_from_url(site_url: str) -> str:
    domain = extract_domain(site_url)
    # wobot.gamer.gd -> wobot_gamer_gd
    return re.sub(r'[^a-zA-Z0-9]', '_', domain.lower())
```

2. **Service Initialization**:
```python
class ElasticsearchService:
    def __init__(self, tenant_id: str = None):
        self.tenant_id = tenant_id or "default"
        self.index_name = f"{self.tenant_id}_products"
        self.coupon_index = f"{self.tenant_id}_coupons"
        self.category_index = f"{self.tenant_id}_categories"
```

3. **Data Isolation**:
```python
# Tenant A searches only in their index
await es.search(index="wobot_gamer_gd_products", body=query)

# Tenant B searches only in their index  
await es.search(index="fashion_boutique_com_products", body=query)
```

### Benefits of Index-Based Isolation

✅ **Complete Data Separation**: Impossible for tenants to see each other's data
✅ **Performance**: Each tenant's queries only search their own data
✅ **Scalability**: Can handle unlimited tenants
✅ **Security**: No risk of data leakage
✅ **Independent Scaling**: Can optimize indexes per tenant

## PostgreSQL Multi-Tenancy

### Row-Level Isolation
PostgreSQL uses `site_url` column for tenant isolation:

```sql
-- All tables include site_url for tenant identification
CREATE TABLE chat_history (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    site_url VARCHAR(255), -- Tenant identifier
    message TEXT NOT NULL,
    response TEXT NOT NULL,
    -- ... other columns
);

CREATE INDEX idx_chat_history_site_user ON chat_history(site_url, user_id);
```

### How It Works

1. **Data Storage**:
```python
# Store with tenant context
await db_service.store_chat_history(
    user_id="user123",
    message="hello",
    response="hi there",
    site_url="https://wobot.gamer.gd"  # Tenant identifier
)
```

2. **Data Retrieval**:
```python
# Query with tenant filter
async def get_chat_history(self, user_id: str, site_url: str = None):
    if site_url:
        cur.execute("""
            SELECT message, response, timestamp 
            FROM chat_history 
            WHERE user_id = %s AND site_url = %s
            ORDER BY timestamp DESC
        """, (user_id, site_url))
```

3. **Tenant Registration**:
```sql
-- Tenants table tracks all registered tenants
CREATE TABLE tenants (
    id SERIAL PRIMARY KEY,
    site_url VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(100) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Benefits of Row-Level Isolation

✅ **Shared Infrastructure**: Single database instance
✅ **Cost Effective**: No need for separate databases
✅ **Easy Backup**: Single backup covers all tenants
✅ **Cross-Tenant Analytics**: Possible when needed
✅ **Simpler Management**: One database to maintain

## Service Manager Architecture

The ServiceManager ensures each tenant gets isolated service instances:

```python
class ServiceManager:
    _es_services: dict = {}      # tenant_id -> ElasticsearchService
    _product_services: dict = {} # tenant_id -> ProductService
    _coupon_services: dict = {}  # tenant_id -> CouponService
    
    def get_product_service(self, site_url: str) -> ProductService:
        tenant_id = extract_tenant_from_url(site_url)
        
        if tenant_id not in self._product_services:
            # Create tenant-specific services
            domain_settings = DomainSettings.from_site_url(site_url)
            es_service = self.get_es_service(site_url)
            
            self._product_services[tenant_id] = ProductService(
                es_service=es_service,
                domain_settings=domain_settings
            )
        
        return self._product_services[tenant_id]
```

## Data Flow Example

### New Tenant Registration
```
1. Customer adds widget: <script src="https://ai-service.com/static/script.js"></script>
2. Widget detects domain: https://newstore.com
3. First API call triggers tenant registration
4. System creates:
   - ES indexes: newstore_com_products, newstore_com_coupons, newstore_com_categories
   - DB record: INSERT INTO tenants (site_url, tenant_id) VALUES (...)
   - Fetches data from newstore.com/wp-json/mcp/v1/rpc
   - Indexes products, categories, coupons in tenant-specific indexes
```

### Query Processing
```
1. User asks: "show me gaming products"
2. Widget sends: POST /api/chat/ {"site_url": "https://newstore.com", ...}
3. System extracts tenant_id: "newstore_com"
4. Gets tenant services: product_service = service_manager.get_product_service(site_url)
5. Searches in: "newstore_com_products" index only
6. Returns: Only products from newstore.com
```

## Security & Isolation Guarantees

### Elasticsearch
- **Physical Separation**: Each tenant has separate indexes
- **No Cross-Tenant Queries**: Impossible to accidentally query another tenant's data
- **Index-Level Permissions**: Can set per-index access controls

### PostgreSQL  
- **Query-Level Filtering**: All queries include site_url filter
- **Index Optimization**: Indexes on (site_url, user_id) for fast queries
- **Foreign Key Constraints**: Ensure data integrity per tenant

### Application Level
- **Service Isolation**: Each tenant gets separate service instances
- **Configuration Isolation**: Tenant-specific settings and branding
- **Memory Isolation**: No shared state between tenant requests

## Performance Characteristics

### Elasticsearch
- **Query Performance**: O(tenant_data_size) not O(total_data_size)
- **Index Size**: Each tenant index is smaller = faster queries
- **Parallel Processing**: Can query multiple tenant indexes simultaneously
- **Memory Usage**: Only tenant-specific data loaded in memory

### PostgreSQL
- **Query Performance**: Indexes on site_url ensure fast filtering
- **Connection Pooling**: Shared connections across tenants
- **Storage**: Efficient row-level storage with proper indexing

## Monitoring & Maintenance

### Per-Tenant Metrics
```python
# Monitor per tenant
- Index sizes: GET /_cat/indices/*_products
- Query performance: Per-index query times
- Data growth: Track index document counts
- Error rates: Per-tenant error tracking
```

### Maintenance Operations
```python
# Per-tenant operations
- Reindex: Only specific tenant indexes
- Backup: Can backup per tenant or all together
- Scaling: Add more ES nodes as tenant count grows
- Cleanup: Remove tenant indexes when tenant churns
```

This architecture provides true multi-tenancy with complete data isolation, excellent performance, and easy scalability while maintaining cost efficiency.