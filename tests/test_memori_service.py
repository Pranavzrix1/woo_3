# tests/test_memori_service.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.memori_service import MemoriService

@pytest.fixture
def mock_memori_client():
    client = MagicMock()
    client.store_memory = AsyncMock(return_value=True)
    client.search_memories = AsyncMock(return_value=[])
    client.delete_user_memories = AsyncMock(return_value=True)
    return client

@pytest.fixture
def memori_service(mock_memori_client):
    service = MemoriService()
    service.client = mock_memori_client
    return service

@pytest.mark.asyncio
async def test_store_conversation_success(memori_service, mock_memori_client):
    """Test successful conversation storage"""
    result = await memori_service.store_conversation(
        user_id="test_user",
        user_message="I need headphones",
        assistant_response="Here are some great options",
        metadata={"intent": "product_search"}
    )
    
    assert result is True
    mock_memori_client.store_memory.assert_called_once()

@pytest.mark.asyncio
async def test_store_conversation_no_client():
    """Test conversation storage without client"""
    service = MemoriService()
    service.client = None
    
    result = await service.store_conversation("user", "message", "response")
    assert result is False

@pytest.mark.asyncio
async def test_get_relevant_memories_success(memori_service, mock_memori_client):
    """Test successful memory retrieval"""
    mock_memory = MagicMock()
    mock_memory.content = "User likes wireless headphones"
    mock_memory.timestamp = "2024-01-01"
    mock_memory.metadata = {"category": "electronics"}
    
    mock_memori_client.search_memories.return_value = [mock_memory]
    
    memories = await memori_service.get_relevant_memories("test_user", "headphones")
    
    assert len(memories) == 1
    assert memories[0]["content"] == "User likes wireless headphones"
    assert memories[0]["metadata"]["category"] == "electronics"

@pytest.mark.asyncio
async def test_get_relevant_memories_no_client():
    """Test memory retrieval without client"""
    service = MemoriService()
    service.client = None
    
    memories = await service.get_relevant_memories("user", "query")
    assert memories == []

@pytest.mark.asyncio
async def test_clear_user_memories_success(memori_service, mock_memori_client):
    """Test successful memory clearing"""
    result = await memori_service.clear_user_memories("test_user")
    
    assert result is True
    mock_memori_client.delete_user_memories.assert_called_once_with(user_id="test_user")

@pytest.mark.asyncio
async def test_clear_user_memories_no_client():
    """Test memory clearing without client"""
    service = MemoriService()
    service.client = None
    
    result = await service.clear_user_memories("user")
    assert result is False