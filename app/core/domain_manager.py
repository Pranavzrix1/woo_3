# app/core/domain_manager.py
import re
from urllib.parse import urlparse
from typing import Optional
from pydantic import BaseModel

class DomainSettings(BaseModel):
    site_url: str
    tenant_id: str
    product_endpoint: str
    base_product_url: str
    
    @classmethod
    def from_site_url(cls, site_url: str) -> 'DomainSettings':
        tenant_id = extract_tenant_from_url(site_url)
        return cls(
            site_url=site_url,
            tenant_id=tenant_id,
            product_endpoint=f"{site_url}/wp-json/mcp/v1/rpc",
            base_product_url=f"{extract_base_url(site_url)}/product"
        )

def extract_tenant_from_url(site_url: str) -> str:
    """Convert domain to safe tenant identifier"""
    domain = extract_domain(site_url)
    # wobot.gamer.gd -> wobot_gamer_gd
    return re.sub(r'[^a-zA-Z0-9]', '_', domain.lower())

def extract_domain(site_url: str) -> str:
    """Extract domain from URL"""
    parsed = urlparse(site_url)
    return parsed.netloc or parsed.path

def extract_base_url(site_url: str) -> str:
    """Extract base URL without path"""
    parsed = urlparse(site_url)
    return f"{parsed.scheme}://{parsed.netloc}"

class TenantRegistry:
    """Manage tenant registration and validation"""
    
    @staticmethod
    async def register_tenant(site_url: str) -> bool:
        """Register new tenant domain"""
        from app.services.database_service import DatabaseService
        db_service = DatabaseService()
        
        try:
            tenant_id = extract_tenant_from_url(site_url)
            await db_service.register_tenant(site_url, tenant_id)
            return True
        except Exception as e:
            print(f"Tenant registration failed: {e}")
            return False
    
    @staticmethod
    async def tenant_exists(site_url: str) -> bool:
        """Check if tenant is registered"""
        from app.services.database_service import DatabaseService
        db_service = DatabaseService()
        
        try:
            return await db_service.tenant_exists(site_url)
        except Exception:
            return False
    
    @staticmethod
    async def validate_domain(site_url: str) -> bool:
        """Validate domain accessibility with proper POST request"""
        import httpx
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{site_url}/wp-json/mcp/v1/rpc",
                    json={
                        "jsonrpc": "2.0",
                        "method": "get_products",
                        "params": {},
                        "id": 1
                    },
                    headers={"Content-Type": "application/json"}
                )
                return response.status_code == 200 and "result" in response.json()
        except Exception:
            return False