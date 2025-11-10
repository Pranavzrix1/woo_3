# tests/test_chat_with_memory.py
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

@pytest.fixture
def mock_memori_service():
    service = AsyncMock()
    service.get_relevant_memories.return_value = [
        {"content": "User previously bought wireless headphones", "timestamp": "2024-01-01", "metadata": {}}
    ]
    service.store_conversation.return_value = True
    return service

@pytest.mark.asyncio
async def test_chat_endpoint_with_memory(mock_memori_service):
    """Test chat endpoint integrates with memory service"""
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori_service):
        response = client.post("/api/chat/", json={
            "user_id": "test_user_123",
            "message": "I need new headphones"
        })
    
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "intent" in data
    
    # Verify memory service was called
    mock_memori_service.get_relevant_memories.assert_called_once()
    mock_memori_service.store_conversation.assert_called_once()

def test_chat_endpoint_requires_user_id():
    """Test that user_id is required"""
    response = client.post("/api/chat/", json={
        "message": "Hello"
    })
    
    assert response.status_code == 422  # Validation error

@pytest.mark.asyncio
async def test_chat_with_memory_context(mock_memori_service):
    """Test that memory context is passed to agents"""
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori_service):
        with patch('app.agents.multilingual_agent.MultilingualAgent.process') as mock_process:
            mock_process.return_value = {"response": "Test response"}
            
            response = client.post("/api/chat/", json={
                "user_id": "test_user_123",
                "message": "Show me products"
            })
            
            # Verify memory context was included
            call_args = mock_process.call_args
            context = call_args[0][2]  # Third argument is context
            assert 'memory_context' in context
            assert "User previously bought wireless headphones" in context['memory_context']