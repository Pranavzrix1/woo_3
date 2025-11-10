from fastapi import APIRouter
from pydantic import BaseModel
from app.services.intent_handler import IntentHandler
import json

from typing import Optional, List, Dict

from app.agents.sales_executive_agent import SalesExecutiveAgent
from app.agents.product_finder_agent import ProductFinderAgent
from app.agents.general_agent import GeneralAgent
from app.agents.category_finder_agent import CategoryFinderAgent
from app.agents.multilingual_agent import MultilingualAgent


class ChatRequest(BaseModel):
    site_url: str  # Required - must come from plugin
    message: str
    user_id: str  # Required - must be provided by plugin
    context: Optional[dict] = None
    last_viewed_product: Optional[dict] = None
    cart: Optional[dict] = None
    user_email: Optional[str] = None
    session_id: Optional[str] = None
    conversation_history: Optional[List[Dict[str, str]]] = []


router = APIRouter()


@router.post("")
@router.post("/")
async def chat_endpoint(request: ChatRequest):
    from app.core.domain_manager import TenantRegistry, DomainSettings
    
    # Auto-register and validate all domains
    print(f"Processing request for domain: {request.site_url}")
    
    # Check if tenant exists, if not register and index
    if not await TenantRegistry.tenant_exists(request.site_url):
        print(f"🆕 New tenant detected: {request.site_url}")
        
        # Validate domain has WooCommerce endpoint
        try:
            if not await TenantRegistry.validate_domain(request.site_url):
                return {"error": "Invalid domain - WooCommerce MCP plugin not found"}
        except Exception as e:
            print(f"Domain validation failed for {request.site_url}: {e}")
            return {"error": "Invalid domain - WooCommerce MCP plugin not found"}
        
        # Register new tenant
        await TenantRegistry.register_tenant(request.site_url)
        print(f"✅ Tenant registered: {request.site_url}")
        
        # Trigger immediate product, category, and coupon indexing for new tenant
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(request.site_url)
        coupon_service = service_manager.get_coupon_service(request.site_url)
        
        print(f"🔄 Starting full data indexing for: {request.site_url}")
        try:
            # Run indexing synchronously for first request to ensure data is available
            await product_service.fetch_and_index_products()
            await product_service.fetch_and_index_categories()
            coupon_count = await coupon_service.refresh_coupons()
            print(f"✅ Full data indexing completed for: {request.site_url} (products, categories, {coupon_count} coupons)")
        except Exception as e:
            print(f"❌ Data indexing failed for {request.site_url}: {e}")
    else:
        print(f"✅ Existing tenant: {request.site_url}")
    
    # Use tenant-specific services only
    from app.services.service_manager import service_manager
    memory_service = service_manager.get_memory_service()
    """
    Main chat endpoint: classify intent, route to appropriate agent.
    If a coupon-related query is detected, it routes to CouponAgent and returns immediately.
    """
    intent_service = IntentHandler()

    # First detect language and translate for intent classification
    multilingual_agent = MultilingualAgent()
    
    # Get English version for intent detection
    try:
        lang_result = multilingual_agent.language_processor(user_query=request.message)
        english_query = lang_result.english_query
        detected_language = lang_result.detected_language
    except:
        english_query = request.message
        detected_language = 'en'
    
    # classify intent on English query
    intent, confidence = intent_service.classify_intent(english_query)
    print(f"[chat] intent='{intent}', confidence='{confidence}', lang='{detected_language}', message='{request.message[:120]}'")
    
    # Simple session memory for coupon context
    session_memory = {}
    if hasattr(request, 'session_id') and request.session_id:
        if not hasattr(chat_endpoint, '_sessions'):
            chat_endpoint._sessions = {}
        session_memory = chat_endpoint._sessions.get(request.session_id, {})
        
        # Remember last coupon query
        if intent == 'coupon':
            session_memory['last_coupon_query'] = request.message
            session_memory['coupon_context'] = True
        
        chat_endpoint._sessions[request.session_id] = session_memory

    # --- coupon routing: check on English query ---
    msg_lower = english_query.lower()
    coupon_keywords = ("coupon", "promo code", "promocode", "voucher")
    coupon_phrases = ("can i use coupon", "how much will i save with", "calculate price with", "final price with", "use coupon on", "apply coupon to", 
                     "be applied to", "savings with coupon", "final amount with", "final cost with")
    is_coupon_query = any(k in msg_lower for k in coupon_keywords) or any(p in msg_lower for p in coupon_phrases)

    if is_coupon_query or intent == "coupon":
        try:
            from app.agents.coupon_agent import CouponAgent
            # Get tenant-specific services
            coupon_service = service_manager.get_coupon_service(request.site_url)
            product_service = service_manager.get_product_service(request.site_url)
            coupon_agent = CouponAgent(coupon_service=coupon_service, product_service=product_service)

            # Build minimal chat_context from request.context or other fields
            chat_context = {}
            if getattr(request, "context", None):
                chat_context = request.context
            if hasattr(request, "last_viewed_product"):
                chat_context["last_viewed_product"] = request.last_viewed_product
            if hasattr(request, "cart"):
                chat_context["cart"] = request.cart

            user_email = getattr(request, "user_email", None)

            # Get chat history and memory context for coupon agent
            from app.services.database_service import DatabaseService
            db_service = DatabaseService()
            chat_history = await db_service.get_chat_history(request.user_id, limit=50)
            formatted_chat_history = db_service.format_chat_history_for_context(chat_history)
            
            memories = await memory_service.get_relevant_memories(request.user_id, english_query, limit=50, site_url=request.site_url)
            memory_context = "\n".join([f"Memory: {m['content']}" for m in memories]) if memories else ""
            
            # Add chat history to context
            chat_context['chat_history'] = formatted_chat_history
            
            # Let coupon agent handle the query with full context
            agent_res = await coupon_agent.handle_query(chat_context or {}, request.message, 
                                                      user_email=user_email,
                                                      conversation_history=request.conversation_history or [],
                                                      memory_context=memory_context)

            # agent_res expected to be {"text": "...", "pitches": [...]}
            response_text = agent_res.get("text") if isinstance(agent_res, dict) else str(agent_res)
            intent = "coupon"
            confidence = 0.9

            # include pitches if present
            result = {"response": response_text, "intent": intent, "confidence": confidence}
            if isinstance(agent_res, dict) and "pitches" in agent_res:
                result["pitches"] = agent_res.get("pitches")

            # Handle session for coupon queries too
            try:
                from app.services.database_service import DatabaseService
                db_service = DatabaseService()
                session_id = getattr(request, 'session_id', None)
                if not session_id:
                    session_id = await db_service.get_active_session(request.user_id)
                    if not session_id:
                        session_id = await db_service.create_or_update_session(request.user_id)
                
                stored_session_id = await db_service.store_chat_history(
                    user_id=request.user_id,
                    message=request.message,
                    response=response_text,
                    intent=intent,
                    confidence=confidence,
                    session_id=session_id,
                    site_url=request.site_url
                )
                if stored_session_id:
                    result["session_id"] = stored_session_id
            except Exception as e:
                print(f"Coupon session storage error: {e}")
            
            # return immediately so later agents don't overwrite
            return result
        except Exception as e:
            # If coupon agent fails, fallback to previous pipeline
            print(f"CouponAgent error: {e}")
    # --- end coupon routing override ---

    # Only override for explicit purchase/recommendation intent
    if intent == "product_finder":
        purchase_keywords = ("buy", "purchase", "recommend me", "suggest me", "I want to buy")
        if any(k in english_query.lower() for k in purchase_keywords):
            intent = "sales_executive"
    
    # Get tenant-specific services
    from app.services.service_manager import service_manager
    memory_service = service_manager.get_memory_service()
    
    # Get tenant-specific chat history and memories
    from app.services.database_service import DatabaseService
    db_service = DatabaseService()
    chat_history = await db_service.get_chat_history(request.user_id, limit=50, site_url=request.site_url)
    chat_context = db_service.format_chat_history_for_context(chat_history)
    
    memories = await memory_service.get_relevant_memories(request.user_id, english_query, limit=50, site_url=request.site_url)
    memory_context = "\n".join([f"Memory: {m['content']}" for m in memories]) if memories else ""
    
    # Build context for multilingual agent
    context = {
        'user_id': request.user_id,
        'session_id': getattr(request, 'session_id', None),
        'last_viewed_product': getattr(request, 'last_viewed_product', None),
        'cart': getattr(request, 'cart', None),
        'user_email': getattr(request, 'user_email', None),
        'conversation_history': request.conversation_history or [],
        'chat_history': chat_context,
        'memory_context': memory_context
    }
    
    # Process through multilingual agent with tenant-specific services
    try:
        # Pass site_url to agents for tenant-specific operations
        context['site_url'] = request.site_url
        ml_result = await multilingual_agent.process(request.message, intent, context)
        
        # Normalize response structure for frontend compatibility
        if isinstance(ml_result, dict) and 'response' in ml_result:
            nested_response = ml_result['response']
            response = nested_response
        else:
            response = ml_result

        # Store conversation in Database (removed duplicate - using db_service below)
        
        # Final return with language info
        result = {"response": response, "intent": intent, "confidence": confidence}
        if detected_language != 'en':
            result["detected_language"] = detected_language
        
        # Store in local database with session management
        try:
            # Get or create session
            session_id = getattr(request, 'session_id', None)
            if not session_id:
                session_id = await db_service.get_active_session(request.user_id, site_url=request.site_url)
                if not session_id:
                    session_id = await db_service.create_or_update_session(request.user_id, site_url=request.site_url)
            
            print(f"[DEBUG] Storing chat: user_id={request.user_id}, message='{request.message}', response='{str(response)[:100]}...', intent={intent}")
            
            # Store chat with proper session linking
            # Properly serialize response as JSON if it's a dict
            if isinstance(response, dict):
                response_str = json.dumps(response)
            else:
                response_str = str(response)
                
            stored_session_id = await db_service.store_chat_history(
                user_id=request.user_id,
                message=request.message,
                response=response_str,
                intent=intent,
                confidence=confidence,
                session_id=session_id,
                metadata={"detected_language": detected_language},
                site_url=request.site_url
            )
            
            print(f"[DEBUG] Chat stored successfully with session_id: {stored_session_id}")
            
            # Update session_id in response for frontend
            if stored_session_id:
                result["session_id"] = stored_session_id
                
        except Exception as e:
            print(f"Database storage error: {e}")
            import traceback
            traceback.print_exc()
        
        return result
        
    except Exception as e:
        print(f"Multilingual processing error: {e}")
        # Fallback to English processing with chat history
        from app.agents.general_agent import GeneralAgent
        from app.services.database_service import DatabaseService
        
        general_agent = GeneralAgent()
        db_service = DatabaseService()
        
        # Get chat history for fallback agent
        chat_history = await db_service.get_chat_history(request.user_id, limit=50)
        formatted_chat_history = db_service.format_chat_history_for_context(chat_history)
        
        # Pass chat history to general agent
        response = await general_agent.process(english_query, chat_history=formatted_chat_history)
        
        # Store fallback conversation in database
        try:
            from app.services.database_service import DatabaseService
            db_service = DatabaseService()
            
            session_id = getattr(request, 'session_id', None)
            if not session_id:
                session_id = await db_service.get_active_session(request.user_id)
                if not session_id:
                    session_id = await db_service.create_or_update_session(request.user_id)
            
            # Properly serialize response as JSON if it's a dict
            if isinstance(response, dict):
                response_str = json.dumps(response)
            else:
                response_str = str(response)
                
            await db_service.store_chat_history(
                user_id=request.user_id,
                message=request.message,
                response=response_str,
                intent="general",
                confidence=0.5,
                session_id=session_id,
                metadata={"detected_language": detected_language, "fallback": True}
            )
        except Exception as db_error:
            print(f"Fallback database storage error: {db_error}")
        
        return {"response": response, "intent": "general", "confidence": 0.5}






# from fastapi import APIRouter
# from pydantic import BaseModel
# from app.services.intent_handler import IntentHandler

# from typing import Optional
# from app.agents.sales_executive_agent import SalesExecutiveAgent

# from app.agents.product_finder_agent import ProductFinderAgent
# from app.agents.general_agent import GeneralAgent
# from app.agents.category_finder_agent import CategoryFinderAgent

# # from app.agents.product_finder_agent import ProductFinderAgent  # ← ADD THIS


# class ChatRequest(BaseModel):
#     message: str
#     user_id: Optional[str] = None

# router = APIRouter()

# intent_service = IntentHandler()
# general_agent = GeneralAgent()
# category_agent = CategoryFinderAgent()

# @router.post("")
# @router.post("/")
# async def chat_endpoint(request: ChatRequest):

#     # intent, confidence = await intent_service.classify_intent(request.message)
#     intent, confidence = intent_service.classify_intent(request.message)
#     print(f"[chat] intent='{intent}', confidence='{confidence}', message='{request.message[:120]}'")


#     # --- coupon routing: quick keyword-based override ---
#     msg_lower = (request.message or "").lower()
#     coupon_keywords = ("coupon", "discount", "promo", "promocode", "code", "sale", "offer", "voucher")
#     is_coupon_query = any(k in msg_lower for k in coupon_keywords)

#     if is_coupon_query or intent == "coupon":
#         try:
#             from app.agents.coupon_agent import CouponAgent
#             coupon_agent = CouponAgent()

#             # Build minimal chat_context from request.context or other fields
#             chat_context = {}
#             if getattr(request, "context", None):
#                 chat_context = request.context
#             if hasattr(request, "last_viewed_product"):
#                 chat_context["last_viewed_product"] = request.last_viewed_product
#             if hasattr(request, "cart"):
#                 chat_context["cart"] = request.cart

#             user_email = getattr(request, "user_email", None)

#             agent_res = await coupon_agent.handle_query(chat_context or {}, request.message, user_email=user_email)

#             response = agent_res.get("text") if isinstance(agent_res, dict) else str(agent_res)
#             intent = "coupon"
#             confidence = 0.9
#         except Exception as e:
#             # Log and continue to fallback
#             print(f"CouponAgent error: {e}")
#     # --- end coupon routing override ---



#     # AUTO override: if message looks like a buying/recommendation request, treat as sales_executive
#     if intent != "sales_executive":
#         _m = (request.message or "").lower()
#         _kw = ("buy", "purchase", "recommend", "suggest", "looking for", "need", "want")
#         if any(k in _m for k in _kw):
#             intent = "sales_executive"

#     if intent == "product_finder":
#         product_agent = ProductFinderAgent()  # Use the intelligent agent
#         response = await product_agent.process(request.message)

#     elif intent == "category_finder":  # ← ADD THIS
#         response = await category_agent.process(request.message)

#     elif intent == "sales_executive":
#         sales_agent = SalesExecutiveAgent()
#         response = await sales_agent.process(request.message, user_id=request.user_id)


#     else:
#         # Use LLM for general queries

#         response = await general_agent.process(request.message)
    
#     # persist user message + assistant reply (best-effort, background)
#     import asyncio, datetime, uuid
#     from app.services.elasticsearch_service import ElasticsearchService
#     from app.services.embedding_service import EmbeddingService
#     from app.services.product_service import ProductService

#     async def _index_chat_async(user_id: str, text: str):
#         try:
#             es = ElasticsearchService()
#             emb_svc = EmbeddingService()
#             prod = ProductService()
#             # create a one-line summary (LLM wrapper); fallback to truncated text
#             try:
#                 summary = await prod.generate_short_text(f"Summarize in one short sentence: {text}", max_tokens=40)
#             except Exception:
#                 summary = (text[:200] + "...") if len(text) > 200 else text

#             # attempt embedding (optional)
#             embedding = None
#             try:
#                 embedding = await emb_svc.get_embedding(text)
#             except Exception:
#                 embedding = None

#             doc = {
#                 "user_id": user_id,
#                 "text": text,
#                 "summary": summary,
#                 "created_at": datetime.datetime.utcnow().isoformat()
#             }
#             if embedding:
#                 doc["embedding"] = embedding

#             # index without forcing a refresh (non-blocking)
#             await es.es.index(index="chat_history", id=str(uuid.uuid4()), body=doc, refresh=False)
#         except Exception:
#             # swallow errors so we don't break the chat response
#             pass

#     if request.user_id:
#         try:
#             # index user message and assistant reply in background
#             asyncio.create_task(_index_chat_async(request.user_id, request.message))
#             _reply_text = response if isinstance(response, str) else str(response)
#             asyncio.create_task(_index_chat_async(request.user_id, _reply_text))
#         except Exception:
#             pass

#         # ensure nested objects are JSON serializable
#     from fastapi.encoders import jsonable_encoder
#     from fastapi.responses import JSONResponse

#     payload = {
#         "response": jsonable_encoder(response),
#         "intent": intent,
#         "confidence": confidence
#     }
#     return JSONResponse(content=payload)

