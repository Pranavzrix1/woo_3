# app/services/service_manager.py
from typing import Optional
from app.services.elasticsearch_service import ElasticsearchService
from app.services.product_service import ProductService
from app.services.coupon_service import CouponService
from app.services.redis_service import RedisService
from app.services.memori_service import MemoryService

class ServiceManager:
    _instance = None
    _es_services: dict = {}  # tenant_id -> ElasticsearchService
    _product_services: dict = {}  # tenant_id -> ProductService
    _coupon_services: dict = {}  # tenant_id -> CouponService
    _redis_service: Optional[RedisService] = None
    _memory_service: Optional[MemoryService] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def get_es_service(self, site_url: str = None) -> ElasticsearchService:
        if site_url:
            from app.core.domain_manager import extract_tenant_from_url
            tenant_id = extract_tenant_from_url(site_url)
            if tenant_id not in self._es_services:
                self._es_services[tenant_id] = ElasticsearchService(tenant_id=tenant_id)
            return self._es_services[tenant_id]
        else:
            # Fallback for backward compatibility
            if 'default' not in self._es_services:
                self._es_services['default'] = ElasticsearchService()
            return self._es_services['default']
    
    def get_product_service(self, site_url: str = None) -> ProductService:
        if site_url:
            from app.core.domain_manager import extract_tenant_from_url, DomainSettings
            tenant_id = extract_tenant_from_url(site_url)
            if tenant_id not in self._product_services:
                domain_settings = DomainSettings.from_site_url(site_url)
                es_service = self.get_es_service(site_url)
                self._product_services[tenant_id] = ProductService(
                    es_service=es_service, 
                    domain_settings=domain_settings
                )
            return self._product_services[tenant_id]
        else:
            # Fallback for backward compatibility
            if 'default' not in self._product_services:
                self._product_services['default'] = ProductService(es_service=self.get_es_service())
            return self._product_services['default']
    
    def get_coupon_service(self, site_url: str = None) -> CouponService:
        if site_url:
            from app.core.domain_manager import extract_tenant_from_url, DomainSettings
            tenant_id = extract_tenant_from_url(site_url)
            if tenant_id not in self._coupon_services:
                domain_settings = DomainSettings.from_site_url(site_url)
                es_service = self.get_es_service(site_url)
                self._coupon_services[tenant_id] = CouponService(
                    es_service=es_service, 
                    tenant_id=tenant_id,
                    domain_settings=domain_settings
                )
            return self._coupon_services[tenant_id]
        else:
            # Fallback for backward compatibility
            if 'default' not in self._coupon_services:
                self._coupon_services['default'] = CouponService(es_service=self.get_es_service())
            return self._coupon_services['default']
    
    def get_redis_service(self) -> RedisService:
        if self._redis_service is None:
            self._redis_service = RedisService()
        return self._redis_service
    
    def get_memory_service(self) -> MemoryService:
        if self._memory_service is None:
            self._memory_service = MemoryService()
        return self._memory_service
    
    async def close_all(self):
        """Close all services"""
        for es_service in self._es_services.values():
            await es_service.close()
        for product_service in self._product_services.values():
            await product_service.close()
        for coupon_service in self._coupon_services.values():
            await coupon_service.close()
        if self._redis_service:
            await self._redis_service.close()
        # Memory service doesn't need explicit closing

# Global instance
service_manager = ServiceManager()