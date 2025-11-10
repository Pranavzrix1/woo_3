import psycopg2
from app.config import settings
import json
from datetime import datetime, timedelta
import uuid

def get_db_url():
    """Convert asyncpg URL to psycopg2 format if needed"""
    return settings.database_url.replace('postgresql+asyncpg://', 'postgresql://')

class DatabaseService:
    async def register_tenant(self, site_url: str, tenant_id: str):
        """Register new tenant domain"""
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            cur.execute("""
                INSERT INTO tenants (site_url, tenant_id, status)
                VALUES (%s, %s, 'active')
                ON CONFLICT (site_url) DO NOTHING
            """, (site_url, tenant_id))
            
            conn.commit()
            cur.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Tenant registration error: {e}")
            return False
    
    async def tenant_exists(self, site_url: str) -> bool:
        """Check if tenant is registered"""
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            cur.execute("SELECT id FROM tenants WHERE site_url = %s", (site_url,))
            result = cur.fetchone()
            
            cur.close()
            conn.close()
            return result is not None
        except Exception as e:
            print(f"Tenant check error: {e}")
            return False
    
    async def store_chat_history(self, user_id: str, message: str, response: str, 
                                intent: str = None, confidence: float = None, 
                                session_id: str = None, metadata: dict = None, 
                                site_url: str = None):
        """Store chat interaction with proper session management"""
        # Ensure session exists and is active
        if not session_id:
            session_id = await self.get_active_session(user_id)
            if not session_id:
                session_id = await self.create_or_update_session(user_id)
        else:
            # Update session activity
            await self.create_or_update_session(user_id, session_id)
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            cur.execute("""
                INSERT INTO chat_history (user_id, message, response, intent, confidence, session_id, metadata, site_url)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (user_id, message, response, intent, confidence, session_id, 
                json.dumps(metadata) if metadata else None, site_url))
            
            conn.commit()
            cur.close()
            conn.close()
            return session_id
        except Exception as e:
            print(f"Database store error: {e}")
            return None
    
    async def get_chat_history(self, user_id: str, limit: int = 50, site_url: str = None):
        """Get recent chat history for user"""
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            if site_url:
                cur.execute("""
                    SELECT message, response, timestamp, intent, session_id
                    FROM chat_history 
                    WHERE user_id = %s AND site_url = %s
                    ORDER BY timestamp DESC 
                    LIMIT %s
                """, (user_id, site_url, limit))
            else:
                cur.execute("""
                    SELECT message, response, timestamp, intent, session_id
                    FROM chat_history 
                    WHERE user_id = %s 
                    ORDER BY timestamp DESC 
                    LIMIT %s
                """, (user_id, limit))
            
            rows = cur.fetchall()
            cur.close()
            conn.close()
            # Return in chronological order (oldest first) for context
            history = [dict(zip(['message', 'response', 'timestamp', 'intent', 'session_id'], row)) for row in rows]
            return list(reversed(history))
        except Exception as e:
            print(f"Database fetch error: {e}")
            return []
    
    async def create_or_update_session(self, user_id: str, session_id: str = None, site_url: str = None):
        """Create new session or update existing one"""
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            if not session_id:
                session_id = str(uuid.uuid4())
            
            # Insert or update session
            cur.execute("""
                INSERT INTO user_sessions (user_id, session_id, created_at, last_activity, site_url)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (session_id) 
                DO UPDATE SET last_activity = EXCLUDED.last_activity
            """, (user_id, session_id, datetime.utcnow(), datetime.utcnow(), site_url))
            
            conn.commit()
            cur.close()
            conn.close()
            return session_id
        except Exception as e:
            print(f"Session create/update error: {e}")
            return session_id or str(uuid.uuid4())
    
    def format_chat_history_for_context(self, chat_history):
        """Format chat history for agent context with better product search visibility"""
        if not chat_history:
            return ""
        
        formatted = []
        for chat in chat_history:
            formatted.append(f"User: {chat['message']}")
            
            # Handle different response types
            response = chat['response']
            intent = chat.get('intent', '')
            
            # If it's a sales_executive response with product recommendations
            if intent == 'sales_executive' and isinstance(response, str):
                try:
                    # Try to parse JSON response
                    import json
                    response_data = json.loads(response)
                    if isinstance(response_data, dict) and 'recommendations' in response_data:
                        # Extract product names for better context
                        products = [prod.get('name', '') for prod in response_data.get('recommendations', [])]
                        pitch = response_data.get('pitch', '')
                        formatted.append(f"Assistant: {pitch} Recommended products: {', '.join(products)}")
                    else:
                        formatted.append(f"Assistant: {response}")
                except:
                    formatted.append(f"Assistant: {response}")
            else:
                formatted.append(f"Assistant: {response}")
        
        return "\n".join(formatted)
    
    async def get_active_session(self, user_id: str, timeout_minutes: int = 30, site_url: str = None):
        """Get user's active session within timeout period"""
        result = None
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            timeout_time = datetime.utcnow() - timedelta(minutes=timeout_minutes)
            
            if site_url:
                cur.execute("""
                    SELECT session_id FROM user_sessions 
                    WHERE user_id = %s AND site_url = %s AND last_activity > %s 
                    ORDER BY last_activity DESC LIMIT 1
                """, (user_id, site_url, timeout_time))
            else:
                cur.execute("""
                    SELECT session_id FROM user_sessions 
                    WHERE user_id = %s AND last_activity > %s 
                    ORDER BY last_activity DESC LIMIT 1
                """, (user_id, timeout_time))
            
            result = cur.fetchone()
            cur.close()
            conn.close()
            return result[0] if result else None
        except Exception as e:
            print(f"Get active session error: {e}")
            return None
    
    async def cleanup_expired_sessions(self, timeout_hours: int = 24):
        """Remove expired sessions"""
        try:
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            cutoff_time = datetime.utcnow() - timedelta(hours=timeout_hours)
            
            cur.execute("""
                DELETE FROM user_sessions WHERE last_activity < %s
            """, (cutoff_time,))
            
            conn.commit()
            cur.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Session cleanup error: {e}")
            return False