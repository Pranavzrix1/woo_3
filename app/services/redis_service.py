import redis.asyncio as redis
import json
import hashlib
from typing import Any, Optional
from app.config import settings

class RedisService:
    def __init__(self):
        self.redis = redis.from_url(settings.redis_url, decode_responses=True)
        self.default_ttl = 300  # 5 minutes
    
    async def close(self):
        """Close Redis connection"""
        try:
            await self.redis.close()
        except Exception as e:
            print(f"RedisService.close error: {e}")
    
    def _generate_key(self, prefix: str, query: str, limit: int = 10, site_url: str = None) -> str:
        """Generate tenant-specific cache key from query parameters"""
        # Include site_url to make cache tenant-specific
        site_key = hashlib.md5(site_url.encode()).hexdigest()[:8] if site_url else "default"
        key_data = f"{prefix}:{site_key}:{query.lower().strip()}:{limit}"
        return hashlib.md5(key_data.encode()).hexdigest()
    
    async def get_cached_search(self, query: str, limit: int = 10, site_url: str = None) -> Optional[list]:
        """Get cached search results for specific tenant"""
        try:
            key = self._generate_key("search", query, limit, site_url)
            cached = await self.redis.get(key)
            if cached:
                print(f"[CACHE HIT] Site: {site_url}, Query: {query}, Key: {key}")
                return json.loads(cached)
            else:
                print(f"[CACHE MISS] Site: {site_url}, Query: {query}, Key: {key}")
                return None
        except Exception as e:
            print(f"[CACHE ERROR] {e}")
            return None
    
    async def cache_search(self, query: str, results: list, limit: int = 10, ttl: int = None, site_url: str = None):
        """Cache search results for specific tenant"""
        try:
            key = self._generate_key("search", query, limit, site_url)
            await self.redis.setex(key, ttl or self.default_ttl, json.dumps(results))
            print(f"[CACHE SET] Site: {site_url}, Query: {query}, Results: {len(results)}, TTL: {ttl or self.default_ttl}s")
        except Exception as e:
            print(f"[CACHE SET ERROR] {e}")
    
    async def invalidate_search_cache(self):
        """Clear all search cache"""
        try:
            keys = await self.redis.keys("search:*")
            if keys:
                await self.redis.delete(*keys)
        except Exception as e:
            print(f"Cache invalidation error: {e}")