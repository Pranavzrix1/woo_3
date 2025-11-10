from typing import List, Dict, Any, Optional
import logging
import json
import re

from app.services.elasticsearch_service import ElasticsearchService
from app.services.product_service import ProductService

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class SalesExecutiveAgent:
    """
    SalesExecutiveAgent: given a user query, generates a short sales pitch and
    a set of enriched product recommendations. 
    
    Bugfixes / improvements included:
    - Use ProductService.find_product_by_title and ProductService.search_products to fetch full product _source
      (previous code used a lightweight search that returned only id/name, causing image/price/url to be null).
    - More robust image extraction (handles strings, list[str], list[dict], dict with 'src'/'url').
    - Robust price parsing (strip currency symbols and commas).
    - Graceful fallbacks and logging for easier debugging.
    """

    def __init__(
        self,
        es: Optional[ElasticsearchService] = None,
        product_svc: Optional[ProductService] = None,
        top_k: int = 3,
        site_url: Optional[str] = None,
    ):
        self.es = es or ElasticsearchService()
        self.product_svc = product_svc or ProductService()
        self.top_k = top_k
        self.site_url = site_url



    def _clean_html(self, text: Optional[str]) -> str:
        if not text:
            return ""
        return re.sub(r"<[^>]+>", "", text).strip()

    def _extract_image(self, image_field: Any) -> Optional[str]:
        """
        Accepts many shapes:
        - None
        - string URL
        - list of strings
        - dict (maybe {'src': '...', 'url': '...'})
        - list of dicts
        Returns a single image URL or None
        """
        try:
            if not image_field:
                return None
            if isinstance(image_field, str):
                return image_field
            if isinstance(image_field, dict):
                return image_field.get("src") or image_field.get("url") or image_field.get("image")
            if isinstance(image_field, (list, tuple)) and image_field:
                first = image_field[0]
                if isinstance(first, str):
                    return first
                if isinstance(first, dict):
                    return first.get("src") or first.get("url") or first.get("image")
            return None
        except Exception:
            return None

    def _parse_price(self, price_val: Any) -> Optional[float]:
        if price_val is None:
            return None
        try:
            if isinstance(price_val, (int, float)):
                return float(price_val)
            s = str(price_val).strip()
            # remove currency symbols and commas
            s = re.sub(r"[^\d\.\-]", "", s)
            if s == "":
                return None
            return float(s)
        except Exception:
            return None

    def _process_product(self, prod: Dict[str, Any]) -> Dict[str, Any]:
        if not prod:
            logger.warning(f"[SALES_AGENT] _process_product: Empty product data")
            return {}
            
        logger.info(f"[SALES_AGENT] _process_product: Processing product with keys: {list(prod.keys())}")
        
        # Some indexes store product fields under different names; try common fallbacks
        name = prod.get("name") or prod.get("title") or prod.get("product_name") or ""
        logger.info(f"[SALES_AGENT] _process_product: Extracted name: '{name}'")
        
        description = self._clean_html(prod.get("description") or prod.get("short_description") or "")
        logger.info(f"[SALES_AGENT] _process_product: Description length: {len(description)}")
        
        price = self._parse_price(prod.get("price") or prod.get("regular_price") or prod.get("sale_price"))
        logger.info(f"[SALES_AGENT] _process_product: Parsed price: {price}")
        
        # image fields: images, image, featured_image, thumbnail, image_url
        image = None
        for key in ("images", "image", "featured_image", "thumbnail", "image_url", "img", "picture"):
            if key in prod and prod.get(key):
                image = self._extract_image(prod.get(key))
                if image:
                    logger.info(f"[SALES_AGENT] _process_product: Found image from '{key}': {image[:50]}...")
                    break
        if not image:
            logger.warning(f"[SALES_AGENT] _process_product: No image found")
            
        # url/permalink
        url = prod.get("url") or prod.get("permalink") or prod.get("link") or prod.get("product_url") or ""
        logger.info(f"[SALES_AGENT] _process_product: URL: {url}")
        
        category = prod.get("category") or prod.get("categories") or ""
        # normalize category when list
        if isinstance(category, (list, tuple)) and category:
            category = ", ".join([str(c) for c in category])
        logger.info(f"[SALES_AGENT] _process_product: Category: '{category}'")
        
        stock_status = prod.get("stock_status") or prod.get("status") or ""
        sku = prod.get("sku") or prod.get("product_sku") or ""
        
        # Always include variations if present
        variations = prod.get("variations", [])
        has_variations = bool(variations)
        
        result = {
            "name": name,
            "description": description,
            "price": price,
            "image": image,
            "url": url,
            "category": category,
            "stock_status": stock_status,
            "sku": sku,
            "variations": variations,
            "has_variations": has_variations,
        }
        
        logger.info(f"[SALES_AGENT] _process_product: Final result: name='{result['name']}', price={result['price']}, has_image={bool(result['image'])}, variations={len(variations)}")
        return result

    def _detect_variation_request(self, query: str) -> Dict[str, Any]:
        """Detect if user is asking about product variations"""
        query_lower = query.lower()
        variation_keywords = {
            'size': ['size', 'sizes', 'small', 'medium', 'large', 'xl', 'xxl', 's', 'm', 'l'],
            'color': ['color', 'colours', 'red', 'blue', 'green', 'black', 'white', 'yellow'],
            'style': ['style', 'styles', 'variant', 'variants', 'variation', 'variations']
        }
        
        detected = {}
        for attr, keywords in variation_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                detected[attr] = True
        
        return detected
    
    def _filter_variations(self, product: Dict[str, Any], query: str) -> List[Dict[str, Any]]:
        """Filter product variations based on query"""
        variations = product.get('variations', [])
        if not variations:
            return []
        
        query_lower = query.lower()
        filtered = []
        
        for variation in variations:
            if isinstance(variation, dict):
                # Check if variation matches query terms
                var_text = f"{variation.get('attributes', {})} {variation.get('description', '')}".lower()
                if any(word in var_text for word in query_lower.split()):
                    filtered.append(variation)
        
        return filtered or variations[:3]  # Return first 3 if no specific match

    def _extract_price_filter(self, query: str) -> dict:
        """Extract price filtering from query"""
        import re
        query_lower = query.lower()
        
        # Price patterns
        under_match = re.search(r'under\s*\$?(\d+)', query_lower)
        below_match = re.search(r'below\s*\$?(\d+)', query_lower)
        less_match = re.search(r'less than\s*\$?(\d+)', query_lower)
        between_match = re.search(r'between\s*\$?(\d+)\s*and\s*\$?(\d+)', query_lower)
        range_match = re.search(r'\$?(\d+)\s*-\s*\$?(\d+)', query_lower)
        
        # Featured products
        featured_keywords = ["featured", "featured products", "popular", "bestseller"]
        is_featured = any(keyword in query_lower for keyword in featured_keywords)
        
        # Cheap/budget keywords
        budget_keywords = ["cheap", "budget", "affordable", "low price"]
        is_budget = any(keyword in query_lower for keyword in budget_keywords)
        
        filter_params = {}
        
        if under_match or below_match or less_match:
            max_price = float(under_match.group(1) if under_match else 
                            below_match.group(1) if below_match else less_match.group(1))
            filter_params['max_price'] = max_price
        elif between_match:
            filter_params['min_price'] = float(between_match.group(1))
            filter_params['max_price'] = float(between_match.group(2))
        elif range_match:
            filter_params['min_price'] = float(range_match.group(1))
            filter_params['max_price'] = float(range_match.group(2))
        elif is_budget:
            filter_params['max_price'] = 25.0  # Default budget threshold
            
        if is_featured:
            filter_params['featured'] = True
            
        return filter_params

    async def process(self, query: str, user_id: Optional[str] = None, conversation_history: list = None, memory_context: str = "", chat_history: str = "") -> Dict[str, Any]:
        logger.info(f"[SALES_AGENT] Starting process - Query: '{query}', User: {user_id}")
        
        # Extract price filters
        price_filters = self._extract_price_filter(query)
        logger.info(f"[SALES_AGENT] Price filters detected: {price_filters}")
        
        # Check for sale/discount intent
        sale_keywords = ["on sale", "sale", "discount", "discounted", "reduced price", "special offer", "deal"]
        is_sale_query = any(keyword in query.lower() for keyword in sale_keywords)
        
        # 1. Get products with filtering if needed
        if price_filters or is_sale_query:
            logger.info(f"[SALES_AGENT] Using filtered search with Elasticsearch")
            
            must_clauses = []
            
            # Price range filters
            if price_filters.get('min_price') or price_filters.get('max_price'):
                price_range = {}
                if price_filters.get('min_price'):
                    price_range['gte'] = price_filters['min_price']
                if price_filters.get('max_price'):
                    price_range['lte'] = price_filters['max_price']
                must_clauses.append({"range": {"price": price_range}})
            
            # Featured products filter
            if price_filters.get('featured'):
                must_clauses.append({"term": {"featured": True}})
            
            # Sale products filter
            if is_sale_query:
                must_clauses.extend([
                    {"range": {"sale_price": {"gt": 0}}},
                    {"script": {"script": "doc['sale_price'].value < doc['regular_price'].value"}}
                ])
            
            # Add product name/category search if present
            search_terms = query
            for price_word in ['under', 'below', 'between', 'cheap', 'budget', 'featured', '$']:
                search_terms = search_terms.replace(price_word, '').strip()
            import re
            search_terms = re.sub(r'\d+', '', search_terms).strip()
            
            if search_terms:
                must_clauses.append({
                    "multi_match": {
                        "query": search_terms,
                        "fields": ["name^3", "description", "category^2"]
                    }
                })
            
            es_query = {"bool": {"must": must_clauses}} if must_clauses else {"match_all": {}}
            
            try:
                response = await self.es.es.search(
                    index=self.es.index_name,  # Use tenant-specific index
                    body={"query": es_query, "size": 15}
                )
                
                actual_products = []
                for hit in response["hits"]["hits"]:
                    product = hit["_source"]
                    product["id"] = hit["_id"]
                    actual_products.append(product)
                    
                logger.info(f"[SALES_AGENT] Found {len(actual_products)} filtered products")
            except Exception as e:
                logger.error(f"[SALES_AGENT] Elasticsearch error: {e}, falling back to regular search")
                actual_products = await self.product_svc.search_products(query, limit=10)
        else:
            # Regular search without filters
            logger.info(f"[SALES_AGENT] Using regular search")
            actual_products = await self.product_svc.search_products(query, limit=10)
            logger.info(f"[SALES_AGENT] Found {len(actual_products)} actual products")
        
        if not actual_products:
            logger.warning(f"[SALES_AGENT] No products found, using fallback search")
            actual_products = await self.product_svc.search_products("", limit=5)  # Get any products
        
        # Extract product names for LLM context
        available_products = [p.get('name', '') for p in actual_products if p.get('name')]
        logger.info(f"[SALES_AGENT] Available products: {available_products[:5]}...")
        
        # 3. Get tenant-specific configuration
        from app.core.tenant_config import TenantConfig
        tenant_config = TenantConfig.get_config(self.site_url) if self.site_url else TenantConfig.DEFAULT_CONFIG
        pitch_context = TenantConfig.get_pitch_context(self.site_url) if self.site_url else ""
        
        # 4. Build LLM prompt with actual product names and tenant context
        context = ""
        if memory_context:
            context += f"User History: {memory_context}\n\n"
        if chat_history:
            context += f"Chat History: {chat_history}\n\n"
        if conversation_history:
            recent = conversation_history[-50:]
            context += "Previous conversation:\n" + "\n".join([f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent]) + "\n\n"
        
        # Check for variation requests
        variation_detected = self._detect_variation_request(query)
        variation_context = ""
        if variation_detected:
            attrs = list(variation_detected.keys())
            variation_context = f"\nIMPORTANT: User is asking about {', '.join(attrs)}. Focus on products with variations in these attributes.\n"
        
        # Add price/featured context to prompt
        filter_context = ""
        if price_filters:
            if price_filters.get('max_price'):
                filter_context += f"\nUser wants products under ${price_filters['max_price']}. "
            if price_filters.get('min_price') and price_filters.get('max_price'):
                filter_context += f"\nUser wants products between ${price_filters['min_price']} and ${price_filters['max_price']}. "
            if price_filters.get('featured'):
                filter_context += "\nUser wants featured/popular products. "
        if is_sale_query:
            filter_context += "\nUser is looking for products on sale/discount. "
        
        prompt = (
            "You are a sales executive. Create a sales pitch and recommend products from our inventory.\n"
            f"BRAND CONTEXT: {pitch_context}\n"
            f"Available products: {', '.join(available_products[:10])}\n\n"
            f"{context}"
            f"{variation_context}"
            f"{filter_context}"
            f"User request: {query}\n\n"
            "Return ONLY valid JSON with:\n"
            "- 'pitch': 1-2 sentence sales pitch matching the brand voice and style\n"
            "- 'recommendations': list of 3-5 product names from available products above\n"
            "Example: {\"pitch\": \"Great options for you!\", \"recommendations\": [\"Lance Premium Hoodie\", \"Red Sauce\"]}"
        )
        
        # 4. Call LLM for pitch and recommendations
        try:
            llm_text = await self.product_svc.generate_short_text(prompt=prompt, max_tokens=200)
            parsed = json.loads(llm_text)
            logger.info(f"[SALES_AGENT] LLM Response: {parsed}")
        except Exception as e:
            logger.error(f"[SALES_AGENT] LLM failed: {e}")
            # Generate tenant-specific fallback pitch
            fallback_pitch = TenantConfig.get_fallback_pitch(self.site_url, {
                'max_price': price_filters.get('max_price'),
                'featured': price_filters.get('featured'),
                'is_sale_query': is_sale_query,
                'variation_detected': variation_detected
            }) if self.site_url else "Check out these great products!"
            parsed = {"pitch": fallback_pitch, "recommendations": available_products[:3]}

        pitch = parsed.get("pitch", "")
        rec_titles = parsed.get("recommendations", [])
        logger.info(f"[SALES_AGENT] Pitch: '{pitch}' | Recommendations: {rec_titles}")

        # 5. Use already detected variation request
        variation_request = variation_detected
        
        # 6. Match recommended titles to actual products and handle variations
        enriched: List[Dict[str, Any]] = []
        seen_products = set()  # Track product names to avoid duplicates
        
        logger.info(f"[SALES_AGENT] Matching {len(rec_titles)} recommendations to actual products")
        
        for title in rec_titles:
            if not title or title in seen_products:
                continue
                
            # Find best matching product from our actual products
            best_match = None
            title_lower = title.lower()
            
            # Try exact name match first
            for prod in actual_products:
                prod_name = prod.get('name', '').lower()
                if prod_name == title_lower:
                    best_match = prod
                    break
            
            # Try partial match if no exact match
            if not best_match:
                for prod in actual_products:
                    prod_name = prod.get('name', '').lower()
                    if title_lower in prod_name or prod_name in title_lower:
                        best_match = prod
                        break
            
            # Use the matched product
            if best_match:
                processed = self._process_product(best_match)
                if processed and processed.get('name'):
                    seen_products.add(processed['name'])
                    enriched.append(processed)
                    logger.info(f"[SALES_AGENT] Matched '{title}' -> '{processed['name']}'")
        
        # 7. If we don't have enough products, add more from actual_products
        max_iterations = len(actual_products)  # Safety limit
        iteration_count = 0
        while len(enriched) < min(5, len(actual_products)) and iteration_count < max_iterations:
            iteration_count += 1
            added_any = False
            for prod in actual_products:
                if prod.get('name') not in seen_products:
                    processed = self._process_product(prod)
                    if processed and processed.get('name'):
                        seen_products.add(processed['name'])
                        enriched.append(processed)
                        added_any = True
                        if len(enriched) >= 5:
                            break
            # Break if no products were added in this iteration
            if not added_any:
                break

        logger.info(f"[SALES_AGENT] Final result - Pitch: '{pitch}', Enriched products: {len(enriched)}")
        for i, prod in enumerate(enriched):
            logger.info(f"[SALES_AGENT] Product {i+1}: {prod.get('name', 'Unknown')} - ${prod.get('price', 'N/A')}")

        # 8. Return response with all product data including variations and filter info
        response = {
            "pitch": pitch,
            "recommendations": enriched,
            "query": query,
            "filters_applied": {
                "price_filters": price_filters,
                "is_sale_query": is_sale_query,
                "variation_request": variation_detected
            }
        }
        
        return response