# tests/test_integration_memory.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

@pytest.mark.asyncio
async def test_end_to_end_memory_flow():
    """Test complete memory integration flow"""
    
    # Mock all services
    mock_memori = AsyncMock()
    mock_memori.get_relevant_memories.return_value = [
        {"content": "User: I love Sony products\nAssistant: Great choice!", "timestamp": "2024-01-01", "metadata": {}}
    ]
    mock_memori.store_conversation.return_value = True
    
    # Mock multilingual agent
    mock_ml_agent = AsyncMock()
    mock_ml_agent.language_processor.return_value = type('obj', (object,), {
        'detected_language': 'en',
        'english_query': 'I need headphones'
    })
    mock_ml_agent.process.return_value = {
        'response': 'Here are some Sony headphones based on your preferences'
    }
    
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori):
        with patch('app.agents.multilingual_agent.MultilingualAgent', return_value=mock_ml_agent):
            
            # First request - should retrieve memories and store conversation
            response = client.post("/api/chat/", json={
                "user_id": "test_user_123",
                "message": "I need new headphones"
            })
            
            assert response.status_code == 200
            data = response.json()
            assert "Sony headphones" in data["response"]
            
            # Verify memory retrieval was called
            mock_memori.get_relevant_memories.assert_called_once_with(
                "test_user_123", "I need headphones", limit=3
            )
            
            # Verify conversation was stored
            mock_memori.store_conversation.assert_called_once()
            store_call = mock_memori.store_conversation.call_args
            assert store_call[1]["user_id"] == "test_user_123"
            assert store_call[1]["user_message"] == "I need new headphones"

def test_memory_service_unavailable():
    """Test system works when memory service is unavailable"""
    
    # Mock memori service that fails
    mock_memori = AsyncMock()
    mock_memori.get_relevant_memories.side_effect = Exception("Service unavailable")
    mock_memori.store_conversation.side_effect = Exception("Service unavailable")
    
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori):
        response = client.post("/api/chat/", json={
            "user_id": "test_user_123",
            "message": "Hello"
        })
        
        # Should still work without memory
        assert response.status_code == 200
        data = response.json()
        assert "response" in data

@pytest.mark.asyncio
async def test_memory_context_in_agent_calls():
    """Test that memory context is properly passed through the system"""
    
    mock_memori = AsyncMock()
    mock_memori.get_relevant_memories.return_value = [
        {"content": "User prefers wireless products", "timestamp": "2024-01-01", "metadata": {}}
    ]
    mock_memori.store_conversation.return_value = True
    
    # Mock the actual agent method to capture the call
    captured_context = {}
    
    async def mock_agent_process(query, intent, context):
        captured_context.update(context)
        return {"response": "Test response"}
    
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori):
        with patch('app.agents.multilingual_agent.MultilingualAgent.process', side_effect=mock_agent_process):
            
            response = client.post("/api/chat/", json={
                "user_id": "test_user_123",
                "message": "Show me products"
            })
            
            assert response.status_code == 200
            
            # Verify memory context was passed to agent
            assert 'memory_context' in captured_context
            assert "User prefers wireless products" in captured_context['memory_context']

def test_user_id_persistence_frontend():
    """Test that frontend generates and maintains user ID"""
    
    # This would be tested in a browser environment
    # Here we just verify the JavaScript code structure
    with open('/Users/nspl/Desktop/Neerja/Neerja/woocommerce/untitled folder/new/ai-product-search/static/script.js', 'r') as f:
        js_content = f.read()
    
    # Verify user ID functions are present
    assert 'getUserId()' in js_content
    assert 'localStorage.getItem' in js_content
    assert 'user_id: getUserId()' in js_content

@pytest.mark.asyncio
async def test_memory_api_integration():
    """Test memory management API endpoints"""
    
    mock_memori = AsyncMock()
    mock_memori.clear_user_memories.return_value = True
    mock_memori.get_relevant_memories.return_value = [{"content": "test"}]
    mock_memori.client = True
    
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori):
        
        # Test memory status
        response = client.get("/api/memory/status/test_user")
        assert response.status_code == 200
        data = response.json()
        assert data["has_memories"] is True
        
        # Test memory clearing
        response = client.post("/api/memory/clear", json={"user_id": "test_user"})
        assert response.status_code == 200
        assert "Memory cleared" in response.json()["message"]