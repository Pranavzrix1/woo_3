import dspy
from typing import Tuple
import os

class IntentClassifier(dspy.Signature):
    """
    Given a user's message, classify the intent as either:
    - 'product_finder' if the user is searching for, asking about, or describing a product or product category.
    - 'category_finder' if asking about categories/product types
    - 'general' for all other queries.
    """
    user_query = dspy.InputField(desc="The user's query or message")
    intent = dspy.OutputField(desc="Return 'product_finder', 'category_finder', or 'general' only.")
    confidence = dspy.OutputField(desc="Confidence score between 0 and 1.")


class IntentHandler:
    """
    Lightweight rule-based fallback intent handler.
    """

    def __init__(self):
        self.dspy_available = False
        try:
            self._dspy_classifier = dspy.ChainOfThought(IntentClassifier)
            self.dspy_available = True
        except Exception:
            self._dspy_classifier = None

    def classify_intent(self, message: str) -> tuple[str, float]:
        q = (message or "").lower()

        # Memory/history keywords - route to general for contextual response
        memory_keywords = ("searched before", "asked before", "previous", "earlier", "what did i", 
                          "remind me", "search history", "what products i", "what i searched",
                          "before", "previously", "my name", "what color i like")
        if any(k in q for k in memory_keywords):
            return "general", 0.95

        # Category keywords - HIGHER PRIORITY than product search
        category_patterns = ["category", "categories", "kind of", "type of", "what categories", 
                           "categories do you have", "what all category", "all category",
                           "show me all categories", "list all categories", "show all categories"]
        if any(k in q for k in category_patterns):
            return "category_finder", 0.92

        # Product search keywords - route to product_finder  
        search_keywords = ("search", "find", "available", "do you have", "list all", "show all","all products","show me all products")
        if any(k in q for k in search_keywords):
            return "product_finder", 0.90
        
        # Sales/recommendation keywords - route to sales_executive
        sales_keywords = ("recommend", "suggest", "looking for", "need", "want", "buy", "purchase", 
                         "show me", "find me", "best", "good", "quality", "types of")
        if any(k in q for k in sales_keywords):
            return "sales_executive", 0.95
            
        # Coupon keywords
        coupon_keywords = ("coupon", "promo", "discount", "code")
        if any(k in q for k in coupon_keywords):
            return "coupon", 0.98
            
        return "general", 0.6