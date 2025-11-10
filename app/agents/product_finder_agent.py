# app/agents/product_finder_agent.py
from app.services.product_service import ProductService
import dspy
 
class ProductQuery(dspy.Signature):
    """Convert natural language to product search query"""
    user_query = dspy.InputField(desc="User's natural language query")
    search_terms = dspy.OutputField(desc="Optimized search terms for product search")
    response_template = dspy.OutputField(desc="How to present the results to user")
 
class ProductFinderAgent:
    def __init__(self):
        self.product_service = None  # Will be set per request
        self.query_optimizer = dspy.ChainOfThought(ProductQuery)
    
    def _get_product_service(self, site_url: str = None):
        """Get tenant-specific product service"""
        if site_url:
            from app.services.service_manager import service_manager
            return service_manager.get_product_service(site_url)
        else:
            # Fallback to default
            if not self.product_service:
                self.product_service = ProductService()
            return self.product_service
    
    # async def process(self, user_query: str) -> str:
    #     # Optimize search query
    #     result = self.query_optimizer(user_query=user_query)
    #     search_terms = result.search_terms
        
    #     # Search products
    #     products = await self.product_service.search_products(search_terms, limit=5)





    async def process(self, user_query: str, conversation_history: list = None, memory_context: str = "", chat_history: str = "", site_url: str = None) -> str:
        try:
            # Build context from history and memory
            context_query = user_query
            context_parts = []
            if chat_history:
                context_parts.append(f"Chat History: {chat_history}")
            if memory_context:
                context_parts.append(f"User History: {memory_context}")
            if conversation_history:
                recent = conversation_history[-50:]
                context = "\n".join([f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent])
                context_parts.append(f"Recent Chat: {context}")
            if context_parts:
                context_query = f"{chr(10).join(context_parts)}\nCurrent request: {user_query}"
            
            # Check for "all products" intent
            show_all_keywords = ["all products", "show all", "list all", "every product", "all items", "everything"]
            is_show_all = any(keyword in user_query.lower() for keyword in show_all_keywords)
            
            if is_show_all:
                # Get all products with higher limit
                product_service = self._get_product_service(site_url)
                products = await product_service.search_products("", limit=50)
                intro_text = "Here are all our available products:"
            else:
                # Optimize search query for specific searches
                try:
                    result = self.query_optimizer(user_query=context_query)
                    search_terms = result.search_terms
                except Exception as e:
                    print(f"Query optimizer error: {e}")
                    search_terms = user_query  # Fallback to original query
                product_service = self._get_product_service(site_url)
                products = await product_service.search_products(search_terms, limit=10)
                intro_text = "Here are the products I found:"
            
            if products:
                product_list = "\n".join([
                    f"• {p['name']} - ${p['price']} ({p['category']})" + 
                    (f" (Was ${p['regular_price']})" if p.get('sale_price', 0) > 0 and p.get('regular_price', 0) > p.get('sale_price', 0) else "")
                    for p in products
                ])
                return f"{intro_text}\n\n{product_list}\n\nWould you like more details about any of these?"
            else:
                if is_show_all:
                    return "I don't have any products available right now. Please try refreshing the product catalog."
                else:
                    return "I don't have any products matching your criteria right now. Could you try a different search term?"
        except Exception as e:
            print(f"ProductFinderAgent error: {e}")
            return "I encountered an error while searching for products. Please try again with a different search term."

        
