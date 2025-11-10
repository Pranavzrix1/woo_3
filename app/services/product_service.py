import httpx
import asyncio
import os
from typing import List, Dict, Any
from app.config import settings
from app.services.elasticsearch_service import ElasticsearchService

class ProductService:
    def __init__(self, es_service=None, domain_settings=None):
        # Use shared ES service or create new one
        self.es = es_service or ElasticsearchService()
        self.es_service = self.es
        self.domain_settings = domain_settings
    
    async def close(self):
        """Close ES client"""
        try:
            if hasattr(self, 'es') and self.es:
                await self.es.close()
        except Exception as e:
            print(f"ProductService.close error: {e}")


        
    async def fetch_products_from_endpoint(self) -> List[Dict[str, Any]]:
        """Fetch products from WordPress with proper data transformation"""
        # Use domain-specific endpoint if available
        if self.domain_settings:
            endpoint = self.domain_settings.product_endpoint
        else:
            # Fallback - should not happen in multi-tenant setup
            raise ValueError("No domain settings provided - multi-tenant setup required")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    endpoint,
                    json={
                        "jsonrpc": "2.0",
                        "method": "get_products",
                        "params": {},
                        "id": 1
                    },
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code == 200:
                    data = response.json()
                    raw_products = data.get("result", [])
                    
                    # Transform WordPress data to our format
                    products = []
                    for item in raw_products:
                        # Only include products with valid prices
                        price_str = item.get("price", "")
                        if not price_str or price_str == "":
                            continue
                            
                        try:
                            price = float(price_str)
                        except (ValueError, TypeError):
                            continue
                            
                        # Extract category names from category objects
                        categories = item.get("categories", [])
                        if isinstance(categories, list) and categories and isinstance(categories[0], dict):
                            category_names = [cat.get("name", "") for cat in categories if cat.get("name")]
                            category_str = ", ".join(category_names) if category_names else "Uncategorized"
                        else:
                            category_str = ", ".join(categories) if categories else "Uncategorized"
                        
                        # Extract tags and brands
                        tags = item.get("tags", [])
                        tag_names = [tag.get("name", "") for tag in tags if isinstance(tag, dict) and tag.get("name")] if tags else []
                        
                        brands = item.get("brands", [])
                        brand_names = [brand.get("name", "") for brand in brands if isinstance(brand, dict) and brand.get("name")] if brands else []
                        
                        # Parse numeric fields safely
                        def safe_float(val, default=0.0):
                            try:
                                return float(val) if val else default
                            except (ValueError, TypeError):
                                return default
                        
                        def safe_int(val, default=0):
                            try:
                                return int(val) if val is not None else default
                            except (ValueError, TypeError):
                                return default
                        
                        products.append({
                            "id": item.get("id"),
                            "name": item.get("name", "Unknown Product"),
                            "description": item.get("description", ""),
                            "price": price,
                            "category": category_str,
                            "sku": item.get("sku", str(item.get("id", ""))),
                            "status": item.get("status", "publish"),
                            "stock_status": item.get("stock_status", "instock"),
                            "images": item.get("images", []),
                            "image": item.get("images", [None])[0] if item.get("images") else None,
                            "url": item.get("permalink") or (
                                f"{self.domain_settings.base_product_url}/{item.get('slug')}/" 
                                if item.get("slug") 
                                else f"{self.domain_settings.base_product_url}/{item.get('id')}/"
                            ),
                            "slug": item.get("slug", ""),
                            # NEW RICH FIELDS
                            "type": item.get("type", "simple"),
                            "regular_price": safe_float(item.get("regular_price")),
                            "sale_price": safe_float(item.get("sale_price")),
                            "price_html": item.get("price_html", ""),
                            "currency": item.get("currency", "USD"),
                            "stock_qty": safe_int(item.get("stock_qty")),
                            "backorders": item.get("backorders", "no"),
                            "tags": tag_names,
                            "brands": brand_names,
                            "short_desc": item.get("short_desc", ""),
                            "average_rating": safe_float(item.get("average_rating")),
                            "review_count": safe_int(item.get("review_count")),
                            "dimensions": item.get("dimensions", {}),
                            "weight": safe_float(item.get("weight")),
                            "shipping_class": item.get("shipping_class", ""),
                            "featured": bool(item.get("featured")) if item.get("featured") is not None else False,
                            "variations": item.get("variations") if item.get("variations") is not None else [],
                            "upsells": item.get("upsells") if item.get("upsells") is not None else [],
                            "cross_sells": item.get("cross_sells") if item.get("cross_sells") is not None else [],
                            "related": item.get("related") if item.get("related") is not None else []
                        })
                    
                    
                    print(f"Successfully processed {len(products)} products")
                    return products
                else:
                    print(f"Error fetching products: {response.status_code}")
                    return []
                    
            except Exception as e:
                print(f"Exception fetching products: {e}")
                return []
    
    async def fetch_and_index_products(self):
        """Fetch products and index them in Elasticsearch"""
        print("Fetching products from WordPress endpoint...")
        products = await self.fetch_products_from_endpoint()
        
        if products:
            print(f"Found {len(products)} products with valid prices")
            print(f"Indexing {len(products)} products...")
            await self.es_service.index_products(products)
            
            # Invalidate search cache when products are updated
            try:
                from app.services.service_manager import service_manager
                redis_service = service_manager.get_redis_service()
                await redis_service.invalidate_search_cache()
                print("Search cache invalidated")
            except Exception:
                pass
            
            print("Products indexed successfully!")
        else:
            print("No products found to index")
    
    async def search_products(self, query: str, limit: int = 10, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Search products with text similarity fallback"""
        try:
            # Get site_url for tenant-specific caching
            site_url = self.domain_settings.site_url if self.domain_settings else None
            
            # Try cache first if enabled
            if use_cache:
                from app.services.service_manager import service_manager
                redis_service = service_manager.get_redis_service()
                cached_results = await redis_service.get_cached_search(query, limit, site_url)
                if cached_results:
                    return cached_results
            
            # Try Elasticsearch first
            results = await self.search_products_with_fallback(query, limit)
            
            # Cache results if caching enabled
            if use_cache and results:
                try:
                    await redis_service.cache_search(query, results, limit, site_url=site_url)
                except Exception:
                    pass  # Don't fail if caching fails
            
            return results
        except Exception as e:
            print(f"Product search error: {e}")
            return []
    
    def _is_relevant(self, query: str, results: List[Dict[str, Any]]) -> bool:
        """Check if search results are relevant to query"""
        if not results:
            return False
        if not query.strip():  # Empty query - all results are relevant
            return True
        
        query_words = query.lower().split()
        relevant_count = 0
        
        for product in results[:3]:  # Check top 3 results
            name = product.get('name', '').lower()
            description = product.get('description', '').lower()
            category = product.get('category', '').lower()
            
            # Check if any query word appears in product fields
            for word in query_words:
                if word in name or word in description or word in category:
                    relevant_count += 1
                    break
        
        # Consider relevant if at least 1 of top 3 results matches
        return relevant_count > 0
    
    async def search_products_with_fallback(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search with Elasticsearch first, then database text similarity fallback"""
        # Try Elasticsearch first
        results = await self.es_service.search_products(query, limit)
        
        # Use fallback if no results OR results are irrelevant
        if results and self._is_relevant(query, results):
            return results
        
        print(f"ES results irrelevant for '{query}', using database fallback")
        
        # Fallback: Use database text similarity
        try:
            from app.models.product import Product
            from sqlalchemy import or_
            from app.core.database import get_db
            
            async for db in get_db():
                products = db.query(Product).filter(
                    or_(
                        Product.name.ilike(f'%{query}%'),
                        Product.description.ilike(f'%{query}%'),
                        Product.category.ilike(f'%{query}%')
                    )
                ).limit(limit).all()
                
                # Convert to dict format
                return [{
                    "id": p.id,
                    "name": p.name,
                    "description": p.description,
                    "price": p.price,
                    "category": p.category,
                    "sku": p.sku,
                    "status": getattr(p, 'status', 'publish'),
                    "stock_status": getattr(p, 'stock_status', 'instock'),
                    "image": getattr(p, 'image', None),
                    "url": getattr(p, 'url', ''),
                    "slug": getattr(p, 'slug', '')
                } for p in products]
        except Exception as e:
            print(f"Database fallback search error: {e}")
            return results  # Return ES results as last resort
        

    async def get_product_categories(self) -> List[Dict[str, Any]]:
        """Fetch product categories from WooCommerce endpoint"""
        # Use domain-specific endpoint if available
        if self.domain_settings:
            endpoint = self.domain_settings.product_endpoint
        else:
            # Fallback - should not happen in multi-tenant setup
            raise ValueError("No domain settings provided - multi-tenant setup required")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                # Call WooCommerce categories endpoint
                response = await client.post(
                    endpoint,
                    json={
                        "jsonrpc": "2.0",  # ← ADD THIS
                        "method": "get_product_categories",
                        "params": {},
                        "id": 1  # ← ADD THIS
                    },
                    headers={"Content-Type": "application/json"}  # ← ADD THIS
                )
                
                if response.status_code == 200:
                    data = response.json()
                    print(f"🔍 Category Response Debug: {data}")  # ← ADD THIS DEBUG LINE
                    
                    # Try multiple response formats
                    if data.get("success"):
                        return data.get("data", [])
                    elif data.get("result"):  # ← ADD THIS (same as products)
                        return data.get("result", [])
                    elif isinstance(data, list):  # ← ADD THIS (direct array)
                        return data
                    else:
                        print(f"❌ Unexpected category response format: {data}")
                
                print(f"Categories fetch failed: {response.status_code}")
                return []
            except Exception as e:
                print(f"Error fetching categories: {e}")
                return []


    async def fetch_and_index_categories(self):
        """Fetch categories from WooCommerce and index in Elasticsearch"""
        categories = await self.get_product_categories()
        
        if categories:
            await self.es_service.index_categories(categories)
            print(f"Indexed {len(categories)} categories")
        else:
            print("No categories to index")

    async def search_categories(self, query: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        """Search categories using Elasticsearch"""
        return await self.es_service.search_categories(query, limit)
    

    async def generate_short_text(self, prompt: str, max_tokens: int = 250) -> str:
        # wrapper around your project's LLM helper (dspy or other).
        # Keep it small — this centralizes LLM use.
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[PRODUCT_SERVICE] generate_short_text called with max_tokens={max_tokens}")
        logger.info(f"[PRODUCT_SERVICE] Prompt preview: {prompt[:200]}...")
        
        try:
            import dspy
            logger.info(f"[PRODUCT_SERVICE] Using DSPy LM for text generation")
            
            # Ensure DSPy is configured
            if not hasattr(dspy.settings, 'lm') or dspy.settings.lm is None:
                from app.config import settings
                logger.info(f"[PRODUCT_SERVICE] Configuring DSPy...")
                api_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")
                
                if not api_key:
                    logger.error(f"[PRODUCT_SERVICE] No API key available")
                    return '{"pitch":"I can help with that.","recommendations": []}'
                
                lm = dspy.LM(f'openai/{settings.openai_model}', api_key=api_key)
                dspy.configure(lm=lm)
                logger.info(f"[PRODUCT_SERVICE] DSPy configured successfully")
            
            # Use DSPy's configured LM
            lm = dspy.settings.lm
            logger.info(f"[PRODUCT_SERVICE] DSPy LM configured: {type(lm)}")
            
            # Generate response
            response = lm(prompt, max_tokens=max_tokens)
            
            # Extract text from response
            if isinstance(response, list) and response:
                result = response[0]
            elif hasattr(response, 'text'):
                result = response.text
            elif isinstance(response, str):
                result = response
            else:
                result = str(response)
                
            logger.info(f"[PRODUCT_SERVICE] LM result: '{result[:100]}...'")
            return result
            
        except ImportError as e:
            logger.error(f"[PRODUCT_SERVICE] DSPy import failed: {e}")
            return '{"pitch":"I can help with that.","recommendations": []}'
        except Exception as e:
            logger.exception(f"[PRODUCT_SERVICE] LLM generation failed: {e}")
            return '{"pitch":"I can help with that.","recommendations": []}'
    
    async def find_product_by_title(self, title: str):
        # try exact lookup then simple search via ES
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[PRODUCT_SERVICE] find_product_by_title: Searching for '{title}'")
        
        try:
            # exact match in products index
            q = {"query": {"match_phrase": {"name.keyword": title}}, "size": 1}
            logger.info(f"[PRODUCT_SERVICE] find_product_by_title: ES query: {q}")
            
            res = await self.es.search(index=self.es.index_name, body=q)
            hits = res.get("hits", {}).get("hits", [])
            
            logger.info(f"[PRODUCT_SERVICE] find_product_by_title: Found {len(hits)} hits")
            
            if hits:
                result = hits[0]["_source"]
                logger.info(f"[PRODUCT_SERVICE] find_product_by_title: Returning product: {result.get('name', 'Unknown')}")
                return result
            else:
                logger.info(f"[PRODUCT_SERVICE] find_product_by_title: No exact match found for '{title}'")
                return None
        except Exception as e:
            logger.exception(f"[PRODUCT_SERVICE] find_product_by_title: Error searching for '{title}': {e}")
            return None


