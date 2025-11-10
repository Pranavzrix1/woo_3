import asyncio
from datetime import datetime, timedelta
from app.services.database_service import DatabaseService

class SessionService:
    def __init__(self):
        self.db_service = DatabaseService()
    
    async def start_cleanup_task(self, interval_hours: int = 6):
        """Start periodic session cleanup task"""
        while True:
            try:
                await self.db_service.cleanup_expired_sessions(timeout_hours=24)
                print(f"Session cleanup completed at {datetime.utcnow()}")
            except Exception as e:
                print(f"Session cleanup error: {e}")
            
            # Wait for next cleanup cycle
            await asyncio.sleep(interval_hours * 3600)
    
    async def get_session_stats(self):
        """Get session statistics"""
        try:
            import psycopg2
            from app.config import settings
            
            conn = psycopg2.connect(settings.database_url)
            cur = conn.cursor()
            
            # Active sessions (last 30 minutes)
            cur.execute("""
                SELECT COUNT(*) FROM user_sessions 
                WHERE last_activity > %s
            """, (datetime.utcnow() - timedelta(minutes=30),))
            active_sessions = cur.fetchone()[0]
            
            # Total sessions today
            cur.execute("""
                SELECT COUNT(*) FROM user_sessions 
                WHERE created_at > %s
            """, (datetime.utcnow() - timedelta(days=1),))
            daily_sessions = cur.fetchone()[0]
            
            cur.close()
            conn.close()
            
            return {
                "active_sessions": active_sessions,
                "daily_sessions": daily_sessions,
                "timestamp": datetime.utcnow().isoformat()
            }
        except Exception as e:
            print(f"Session stats error: {e}")
            return {"error": str(e)}