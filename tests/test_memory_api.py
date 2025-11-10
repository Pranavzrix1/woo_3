# tests/test_memory_api.py
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

@pytest.fixture
def mock_memori_service():
    service = AsyncMock()
    service.clear_user_memories.return_value = True
    service.get_relevant_memories.return_value = [{"content": "test memory"}]
    service.client = True  # Mock client exists
    return service

def test_clear_memory_success(mock_memori_service):
    """Test successful memory clearing"""
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori_service):
        response = client.post("/api/memory/clear", json={
            "user_id": "test_user_123"
        })
    
    assert response.status_code == 200
    data = response.json()
    assert "Memory cleared for user test_user_123" in data["message"]

def test_clear_memory_validation():
    """Test memory clear endpoint validation"""
    response = client.post("/api/memory/clear", json={})
    assert response.status_code == 422  # Validation error

def test_memory_status_with_memories(mock_memori_service):
    """Test memory status endpoint with existing memories"""
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_memori_service):
        response = client.get("/api/memory/status/test_user_123")
    
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == "test_user_123"
    assert data["has_memories"] is True
    assert data["service_available"] is True

def test_memory_status_no_memories():
    """Test memory status endpoint with no memories"""
    mock_service = AsyncMock()
    mock_service.get_relevant_memories.return_value = []
    mock_service.client = True
    
    with patch('app.services.service_manager.service_manager.get_memori_service', return_value=mock_service):
        response = client.get("/api/memory/status/test_user_123")
    
    assert response.status_code == 200
    data = response.json()
    assert data["has_memories"] is False
    assert data["service_available"] is True