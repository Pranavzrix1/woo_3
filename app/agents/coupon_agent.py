# app/agents/coupon_agent.py
from typing import Dict, Any, List, Optional
from app.services.coupon_service import CouponService
from app.services.product_service import ProductService
# from app.core.memory_manager import MemoryManager  # adjust if your project uses different memory API
try:
    from app.core.memory_manager import MemoryManager
except Exception:
    MemoryManager = None
# import asyncio
import asyncio

class CouponAgent:
    def __init__(self, coupon_service=None, product_service=None):
        self.coupon_service = coupon_service or CouponService()
        self.product_service = product_service or ProductService()
        # memory manager / chat history retrieval - adapt to your project
        try:
            self.memory = MemoryManager()
        except Exception:
            self.memory = None

    async def handle_query(self, chat_context: Dict[str, Any], user_query: str, user_email: Optional[str] = None, conversation_history: list = None, memory_context: str = "") -> Dict[str, Any]:
        """
        Main entry point to handle a coupon-related user query.
        """
        query_lower = user_query.lower()
        
        # NEW: Check for memory-related queries
        if any(phrase in query_lower for phrase in ["asked about", "before", "previous", "what coupons did i"]):
            return await self._handle_memory_query(memory_context, user_query)
        
        # Mode 1: List all coupons
        if any(phrase in query_lower for phrase in ["what coupons", "all coupons", "available coupons", "do you have coupons"]):
            return await self._list_all_coupons()
        
        # Mode 2: Check specific coupon eligibility
        if any(phrase in query_lower for phrase in ["which product", "what can use", "eligible for", "apply to"]):
            coupon_code = await self._extract_coupon_code(user_query)
            if coupon_code:
                return await self._check_coupon_eligibility(coupon_code)
        
        # Mode 3: Calculate final price
        if any(phrase in query_lower for phrase in ["final price", "calculate", "how much", "total cost"]):
            return await self._calculate_price_with_coupon(chat_context, user_query, user_email)
        
        # Default: Show applicable coupons for context
        return await self._show_applicable_coupons(chat_context, user_query, user_email)

    async def _list_all_coupons(self) -> Dict[str, Any]:
        """List all available coupons with their details"""
        try:
            # Get all coupons from ES (active + inactive)
            q = {"query": {"match_all": {}}, "size": 50}
            result = await self.coupon_service.es.search(index=self.coupon_service.index, body=q)
            coupons = [hit["_source"] for hit in result.get("hits", {}).get("hits", [])]
            
            if not coupons:
                return {"text": "No coupons are currently available for this store. Please check back later or contact the store for any available promotions.", "coupons": []}
            
            coupon_list = []
            for c in coupons:
                discount_text = f"{c.get('amount_numeric', 0)}% off" if c.get('discount_type') == 'percent' else f"${c.get('amount_numeric', 0)} off"
                expires = f" (expires {c.get('date_expires', 'never')})" if c.get('date_expires') else ""
                status = "✅ Active" if c.get('active_bool') else "❌ Inactive"
                coupon_list.append(f"• **{c.get('code')}** - {discount_text}{expires} {status}")
            
            response = f"Here are all available coupons:\n\n" + "\n".join(coupon_list)
            return {"text": response, "coupons": coupons}
        except Exception as e:
            print(f"[COUPON_AGENT] Error fetching coupons: {e}")
            return {"text": "No coupons are currently available for this store. Please check back later or contact the store for any available promotions.", "coupons": []}
    
    async def _check_coupon_eligibility(self, coupon_code: str) -> Dict[str, Any]:
        """Check which products are eligible for a specific coupon"""
        try:
            # Find the coupon (handle spaced codes)
            q = {"query": {"bool": {"should": [
                {"term": {"code": coupon_code.lower()}},
                {"term": {"code": coupon_code.lower().replace(' ', '')}}
            ]}}}
            result = await self.coupon_service.es.search(index=self.coupon_service.index, body=q)
            hits = result.get("hits", {}).get("hits", [])
            
            if not hits:
                return {"text": f"Coupon '{coupon_code}' not found.", "eligibility": []}
            
            coupon = hits[0]["_source"]
            
            # Check restrictions
            restrictions = []
            if coupon.get("product_ids"):
                restrictions.append(f"Specific products only (IDs: {coupon['product_ids']})")
            elif coupon.get("product_categories"):
                restrictions.append(f"Categories: {', '.join(coupon['product_categories'])}")
            else:
                restrictions.append("All products")
            
            if coupon.get("minimum_amount"):
                restrictions.append(f"Minimum order: ${coupon['minimum_amount']}")
            
            response = f"**{coupon_code}** eligibility:\n" + "\n".join([f"• {r}" for r in restrictions])
            return {"text": response, "eligibility": restrictions}
        except Exception as e:
            return {"text": f"Error checking coupon '{coupon_code}'.", "eligibility": []}
    
    async def _calculate_price_with_coupon(self, chat_context: Dict[str, Any], user_query: str, user_email: Optional[str]) -> Dict[str, Any]:
        """Calculate final price when coupon is applied"""
        # Extract product and coupon from query
        coupon_code = await self._extract_coupon_code(user_query)
        if not coupon_code:
            return {"text": "Please specify which coupon you'd like to use for the calculation.", "calculation": None}
        
        # Get product from context or query
        product = await self._get_product_from_context(chat_context, user_query)
        if not product:
            return {"text": "Please specify which product you'd like to calculate the price for.", "calculation": None}
        
        # Find and apply coupon
        try:
            q = {"query": {"bool": {"should": [
                {"term": {"code": coupon_code.lower()}},
                {"term": {"code": coupon_code.lower().replace(' ', '')}}
            ]}}}
            result = await self.coupon_service.es.search(index=self.coupon_service.index, body=q)
            hits = result.get("hits", {}).get("hits", [])
            
            if not hits:
                return {"text": f"Coupon '{coupon_code}' not found.", "calculation": None}
            
            coupon = hits[0]["_source"]
            calc = self.coupon_service.compute_final_price(product, coupon)
            
            response = f"Price calculation for **{product.get('name')}** with **{coupon_code}**:\n"
            response += f"• Original: ${calc['original_price']}\n"
            response += f"• Final: ${calc['final_price']}\n"
            response += f"• You save: ${calc['savings']}"
            
            return {"text": response, "calculation": calc}
        except Exception as e:
            return {"text": "Error calculating price.", "calculation": None}
    
    async def _extract_coupon_code(self, query: str) -> Optional[str]:
        """Extract coupon code from user query by checking against available coupons"""
        try:
            # Get all available coupon codes from Elasticsearch
            q = {"query": {"match_all": {}}, "size": 100, "_source": ["code"]}
            result = await self.coupon_service.es.search(index=self.coupon_service.index, body=q)
            available_codes = [hit["_source"].get("code", "").lower() for hit in result.get("hits", {}).get("hits", [])]
            
            query_lower = query.lower()
            
            # Check if any available coupon code appears in the query
            for code in available_codes:
                if code and code in query_lower:
                    return code
            
            return None
        except Exception as e:
            print(f"Error extracting coupon code: {e}")
            return None
    
    async def _get_product_from_context(self, chat_context: Dict[str, Any], user_query: str) -> Optional[Dict[str, Any]]:
        """Get product from context or extract from query"""
        # Check context first
        if chat_context and chat_context.get("last_viewed_product"):
            return chat_context["last_viewed_product"]
        
        # Extract product keywords from query and search dynamically
        query_lower = user_query.lower()
        product_keywords = ["hoodie", "shirt", "hat", "hats", "cap", "beverage", "drink", "towel", "bag", "sauce", "tea", "umbrella"]
        
        for keyword in product_keywords:
            if keyword in query_lower:
                try:
                    products = await self.product_service.search_products(keyword, limit=1)
                    if products:
                        return products[0]
                except Exception as e:
                    print(f"Product search error for '{keyword}': {e}")
                    continue
        
        return None
    
    async def _handle_memory_query(self, memory_context: str, user_query: str) -> Dict[str, Any]:
        """Handle memory-related coupon queries"""
        if not memory_context:
            return await self._list_all_coupons()
        
        try:
            # Get all available coupon codes from Elasticsearch
            q = {"query": {"match_all": {}}, "size": 100, "_source": ["code"]}
            result = await self.coupon_service.es.search(index=self.coupon_service.index, body=q)
            available_codes = [hit["_source"].get("code", "") for hit in result.get("hits", {}).get("hits", [])]
            
            # Find which available coupons are mentioned in memory
            memory_lower = memory_context.lower()
            found_codes = []
            for code in available_codes:
                if code and code.lower() in memory_lower:
                    found_codes.append(code)
            
            if found_codes:
                unique_codes = list(set(found_codes))
                response = f"Based on your previous conversations, you asked about these coupons: {', '.join(unique_codes)}"
                return {"text": response, "memory_coupons": unique_codes}
        except Exception as e:
            print(f"Error handling memory query: {e}")
        
        return await self._list_all_coupons()
    
    async def _show_applicable_coupons(self, chat_context: Dict[str, Any], user_query: str, user_email: Optional[str]) -> Dict[str, Any]:
        """Original functionality - show applicable coupons for context"""
        product = await self._get_product_from_context(chat_context, user_query) or {"id": None, "name": "items", "price": 0.0}
        applicable = await self.coupon_service.get_applicable_coupons(product, 0.0, user_email)
        
        if not applicable:
            return {"text": "No coupons apply to your current selection. Ask 'what coupons do you have' to see all available coupons.", "pitches": []}
        
        # Just show the first applicable coupon without auto-calculating
        coupon = applicable[0]
        response = f"You can use coupon **{coupon.get('code')}** on {product.get('name')}. Ask me to calculate the final price if you'd like!"
        return {"text": response, "applicable": applicable}
