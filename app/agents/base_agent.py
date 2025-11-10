import dspy
from abc import ABC, abstractmethod
import os

class BaseAgent(ABC):
    def __init__(self):
        # DSPy configuration is now lazy - happens on first use
        pass
    
    def _ensure_dspy_configured(self):
        """Ensure DSPy is configured before use"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            # Check if DSPy is already configured
            if hasattr(dspy.settings, 'lm') and dspy.settings.lm is not None:
                return True
            
            logger.info(f"[BASE_AGENT] Configuring DSPy...")
            
            # Get API key from settings
            from app.config import settings
            api_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")
            logger.info(f"[BASE_AGENT] OpenAI API key present: {bool(api_key)}")
            
            if not api_key:
                logger.error(f"[BASE_AGENT] No OpenAI API key found")
                return False
            
            # Configure DSPy
            lm = dspy.LM(f'openai/{settings.openai_model}', api_key=api_key)
            dspy.configure(lm=lm)
            
            # Verify configuration
            if hasattr(dspy.settings, 'lm') and dspy.settings.lm is not None:
                logger.info(f"[BASE_AGENT] DSPy configured: {type(dspy.settings.lm)}")
                return True
            else:
                logger.error(f"[BASE_AGENT] DSPy configuration failed")
                return False
                
        except Exception as e:
            logger.exception(f"[BASE_AGENT] DSPy configuration error: {e}")
            return False
    
    @abstractmethod
    async def process(self, query: str, conversation_history: list = None) -> str:
        pass
    
    def check_dspy_config(self):
        """Check if DSPy is properly configured"""
        return self._ensure_dspy_configured()