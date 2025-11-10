# app/api/memory.py
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.services.service_manager import service_manager

router = APIRouter()

class ClearMemoryRequest(BaseModel):
    user_id: str
    site_url: str

@router.post("/clear")
async def clear_user_memory(request: ClearMemoryRequest):
    """Clear all memories for a user in specific tenant"""
    try:
        memory_service = service_manager.get_memory_service()
        success = await memory_service.clear_user_memories(request.user_id, site_url=request.site_url)
        if success:
            return {"message": f"Memory cleared for user {request.user_id} in tenant {request.site_url}"}
        else:
            return {"message": "Memory service unavailable"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status/{user_id}")
async def get_memory_status(user_id: str, site_url: str = Query(..., description="Site URL for tenant identification")):
    """Get memory status for a user in specific tenant"""
    try:
        memory_service = service_manager.get_memory_service()
        memories = await memory_service.get_relevant_memories(user_id, "test", limit=1, site_url=site_url)
        return {
            "user_id": user_id,
            "site_url": site_url,
            "has_memories": len(memories) > 0,
            "service_available": True
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))