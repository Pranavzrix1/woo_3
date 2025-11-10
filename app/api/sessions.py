from fastapi import APIRouter
from app.services.session_service import SessionService

router = APIRouter()

@router.get("/stats")
async def get_session_stats():
    """Get session statistics"""
    session_service = SessionService()
    return await session_service.get_session_stats()

@router.post("/cleanup")
async def cleanup_sessions():
    """Manually trigger session cleanup"""
    session_service = SessionService()
    result = await session_service.db_service.cleanup_expired_sessions()
    return {"success": result, "message": "Session cleanup completed"}