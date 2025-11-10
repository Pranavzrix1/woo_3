import dspy
import json
from typing import Dict, Any
from app.agents.product_finder_agent import ProductFinderAgent
from app.agents.sales_executive_agent import SalesExecutiveAgent
from app.agents.category_finder_agent import CategoryFinderAgent
from app.agents.general_agent import GeneralAgent

class LanguageProcessor(dspy.Signature):
    """Detect language and translate if needed"""
    user_query = dspy.InputField(desc="User's query in any language")
    detected_language = dspy.OutputField(desc="ISO language code (e.g., 'en', 'es', 'fr', 'hi', 'ar')")
    english_query = dspy.OutputField(desc="Query translated to English if not already English")

class ResponseTranslator(dspy.Signature):
    """Translate response back to user's language"""
    english_response = dspy.InputField(desc="Response in English")
    target_language = dspy.InputField(desc="Target language code")
    translated_response = dspy.OutputField(desc="Response translated to target language")

class MultilingualAgent:
    def __init__(self):
        try:
            self.language_processor = dspy.ChainOfThought(LanguageProcessor)
            self.response_translator = dspy.ChainOfThought(ResponseTranslator)
            self.dspy_available = True
        except Exception:
            self.language_processor = None
            self.response_translator = None
            self.dspy_available = False
        
        # Agents will be initialized per request with tenant-specific services
        self.agents = {}
    
    def _ensure_dspy_configured(self):
        """Ensure DSPy is configured before use"""
        try:
            if hasattr(dspy.settings, 'lm') and dspy.settings.lm is not None:
                return True
            
            from app.config import settings
            import os
            api_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")
            
            if not api_key:
                return False
            
            lm = dspy.LM(f'openai/{settings.openai_model}', api_key=api_key)
            dspy.configure(lm=lm)
            return True
        except Exception:
            return False
    
    async def process(self, query: str, intent: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        detected_lang = 'en'
        english_query = query
        agent_response = None
        
        try:
            # Extract conversation history
            history = context.get('conversation_history', []) if context else []
            
            # Build enhanced query with history context
            if history:
                # Keep last 50 messages for context
                recent_history = history[-50:]
                history_text = "\n".join([f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent_history])
                enhanced_query = f"Previous conversation:\n{history_text}\n\nCurrent message: {query}"
            else:
                enhanced_query = query
            
            # Step 1: Detect language and translate to English
            if self.dspy_available and self._ensure_dspy_configured():
                try:
                    lang_result = self.language_processor(user_query=enhanced_query)
                    detected_lang = lang_result.detected_language
                    english_query = lang_result.english_query
                except Exception:
                    # Fallback: assume English
                    detected_lang = 'en'
                    english_query = query
            else:
                # Fallback: assume English
                detected_lang = 'en'
                english_query = query
            
            # Step 2: Route to appropriate agent with English query
            agent_response = await self._route_to_agent(english_query, intent, context)
            
            # Step 3: If not English, translate response back
            if detected_lang.lower() != 'en' and self.dspy_available and self._ensure_dspy_configured():
                try:
                    # Handle object responses (like sales_executive with recommendations)
                    if isinstance(agent_response, dict) and 'recommendations' in agent_response:
                        # Translate the pitch but keep recommendations structure
                        pitch_translation = self.response_translator(
                            english_response=agent_response.get('pitch', ''),
                            target_language=detected_lang
                        )
                        final_response = {
                            'pitch': pitch_translation.translated_response,
                            'recommendations': agent_response['recommendations'],
                            'query': query
                        }
                    else:
                        # Regular string response translation
                        translation_result = self.response_translator(
                            english_response=str(agent_response),
                            target_language=detected_lang
                        )
                        final_response = translation_result.translated_response
                except Exception:
                    # Fallback: return original response
                    final_response = agent_response
            else:
                final_response = agent_response
            
            return {
                "response": final_response,
                "detected_language": detected_lang,
                "original_query": query,
                "english_query": english_query
            }
            
        except Exception as e:
            print(f"MultilingualAgent error: {e}")
            # Fallback to original agent
            return await self._route_to_agent(query, intent, context)
    
    async def _route_to_agent(self, query: str, intent: str, context: Dict[str, Any] = None):
        """Route query to appropriate agent with tenant-specific services"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[MULTILINGUAL_AGENT] Routing to agent: intent='{intent}', query='{query[:50]}...'")
        
        try:
            history = context.get('conversation_history', []) if context else []
            memory_context = context.get('memory_context', '') if context else ''
            chat_history = context.get('chat_history', '') if context else ''
            site_url = context.get('site_url') if context else None
            
            logger.info(f"[MULTILINGUAL_AGENT] Context: history={len(history)} msgs, memory={len(memory_context)} chars, chat_history={len(chat_history)} chars")
            
            # Get tenant-specific services
            from app.services.service_manager import service_manager
            es_service = service_manager.get_es_service(site_url)
            product_service = service_manager.get_product_service(site_url)
            
            if intent == 'coupon':
                logger.info(f"[MULTILINGUAL_AGENT] Using CouponAgent")
                from app.agents.coupon_agent import CouponAgent
                # Get tenant-specific coupon service
                coupon_service = service_manager.get_coupon_service(site_url)
                coupon_agent = CouponAgent(coupon_service=coupon_service, product_service=product_service)
                result = await coupon_agent.handle_query(context or {}, query, 
                                                        user_email=context.get('user_email') if context else None,
                                                        conversation_history=history, 
                                                        memory_context=memory_context)
                logger.info(f"[MULTILINGUAL_AGENT] CouponAgent result type: {type(result)}")
                return result
            elif intent == 'sales_executive':
                logger.info(f"[MULTILINGUAL_AGENT] Using sales_executive agent")
                logger.info(f"[MULTILINGUAL_AGENT] Calling SalesExecutiveAgent.process")
                # Create tenant-specific sales agent
                sales_agent = SalesExecutiveAgent(es=es_service, product_svc=product_service, site_url=site_url)
                result = await sales_agent.process(query, user_id=context.get('user_id') if context else None, conversation_history=history, memory_context=memory_context, chat_history=chat_history)
            elif intent == 'product_finder':
                logger.info(f"[MULTILINGUAL_AGENT] Using product_finder agent")
                logger.info(f"[MULTILINGUAL_AGENT] Calling product_finder.process with memory context")
                # Create tenant-specific product finder agent
                product_agent = ProductFinderAgent()
                result = await product_agent.process(query, conversation_history=history, memory_context=memory_context, chat_history=chat_history, site_url=site_url)
            elif intent == 'category_finder':
                logger.info(f"[MULTILINGUAL_AGENT] Using category_finder agent")
                logger.info(f"[MULTILINGUAL_AGENT] Calling category_finder.process with memory context")
                # Create tenant-specific category finder agent
                category_agent = CategoryFinderAgent(product_service=product_service)
                result = await category_agent.process(query, conversation_history=history, memory_context=memory_context, chat_history=chat_history, site_url=site_url)
            else:
                logger.info(f"[MULTILINGUAL_AGENT] Using general agent")
                logger.info(f"[MULTILINGUAL_AGENT] Calling general.process with full context")
                general_agent = GeneralAgent()
                result = await general_agent.process(query, conversation_history=history, memory_context=memory_context, chat_history=chat_history)
            
            logger.info(f"[MULTILINGUAL_AGENT] Agent {intent} result type: {type(result)}")
            if isinstance(result, dict):
                logger.info(f"[MULTILINGUAL_AGENT] Agent {intent} result keys: {list(result.keys())}")
            
            return result
        except Exception as e:
            logger.exception(f"[MULTILINGUAL_AGENT] Agent routing error: {e}")
            return f"I encountered an error processing your request. Please try again."