# app/services/memory_service.py
from typing import List, Dict, Any, Optional
from app.services.database_service import DatabaseService

class MemoryService:
    def __init__(self):
        self.db_service = DatabaseService()
    
    async def store_conversation(self, user_id: str, user_message: str, assistant_response: str, metadata: Dict[str, Any] = None, site_url: str = None) -> bool:
        """Store conversation in database"""
        try:
            await self.db_service.store_chat_history(
                user_id=user_id,
                message=user_message,
                response=assistant_response,
                intent=metadata.get('intent') if metadata else None,
                confidence=metadata.get('confidence') if metadata else None,
                metadata=metadata,
                site_url=site_url
            )
            return True
        except Exception as e:
            print(f"Memory store error: {e}")
            return False
    
    async def get_relevant_memories(self, user_id: str, query: str, limit: int = 20, site_url: str = None) -> List[Dict[str, Any]]:
        """Get last 20 messages for OpenAI context with tenant isolation"""
        try:
            history = await self.db_service.get_chat_history(user_id, limit=limit, site_url=site_url)
            return [{
                "content": f"User: {h['message']}\nAssistant: {h['response']}",
                "timestamp": h['timestamp'].isoformat() if h.get('timestamp') else "",
                "metadata": {"intent": h.get('intent', "")}
            } for h in history]
        except Exception as e:
            print(f"Memory retrieve error: {e}")
            return []
    
    async def clear_user_memories(self, user_id: str, site_url: str = None) -> bool:
        """Clear user chat history with tenant isolation"""
        try:
            import psycopg2
            from app.config import settings
            conn = psycopg2.connect(settings.database_url.replace('postgresql+asyncpg://', 'postgresql://'))
            cur = conn.cursor()
            if site_url:
                cur.execute("DELETE FROM chat_history WHERE user_id = %s AND site_url = %s", (user_id, site_url))
            else:
                cur.execute("DELETE FROM chat_history WHERE user_id = %s", (user_id,))
            conn.commit()
            cur.close()
            conn.close()
            return True
        except Exception:
            return False