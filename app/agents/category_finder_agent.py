from app.services.product_service import ProductService
import dspy

class CategoryQuery(dspy.Signature):
    """Convert natural language to category search query"""
    user_query = dspy.InputField(desc="User's natural language query about categories")
    search_terms = dspy.OutputField(desc="Optimized search terms for category search")
    response_template = dspy.OutputField(desc="How to present the categories to user")

class CategoryFinderAgent:
    def __init__(self, product_service=None):
        self.product_service = product_service or ProductService()
        self.query_optimizer = dspy.ChainOfThought(CategoryQuery)

    async def process(self, user_query: str, conversation_history: list = None, memory_context: str = "", chat_history: str = "", site_url: str = None) -> str:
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
        
        # Check for "all categories" intent - more flexible matching
        query_lower = user_query.lower()
        show_all_patterns = [
            "all categor", "show all categor", "list all categor", "what categor", 
            "categories do you have", "product categor", "what all categor",
            "show categor", "list categor", "all category", "what category",
            "all categories", "show all categories", "list all categories", 
                   "what categories", "categories do you have", "product categories",
                   "show all category", "all category"
        ]
        is_show_all = any(pattern in query_lower for pattern in show_all_patterns)
        
        if is_show_all:
            # Get all categories
            categories = await self.product_service.search_categories("", limit=50)
            intro_text = "Here are all our product categories:"
        else:
            # Search specific categories
            result = self.query_optimizer(user_query=context_query)
            search_terms = result.search_terms
            categories = await self.product_service.search_categories(search_terms, limit=20)
            intro_text = "Here are the categories I found:"
        
        if categories:
            category_list = "\n".join([
                f"• {cat['name']} ({cat['count']} products)"
                for cat in categories
            ])
            return f"{intro_text}\n\n{category_list}\n\nWould you like to see products from any of these categories?"
        else:
            if is_show_all:
                return "I don't have any categories available right now. Please try refreshing the catalog."
            else:
                return "I don't have any categories matching your request. Could you try a different search?"
