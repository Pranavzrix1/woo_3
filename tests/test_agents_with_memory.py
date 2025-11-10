# tests/test_agents_with_memory.py
import pytest
from unittest.mock import AsyncMock, patch
from app.agents.product_finder_agent import ProductFinderAgent
from app.agents.sales_executive_agent import SalesExecutiveAgent

@pytest.mark.asyncio
async def test_product_finder_with_memory_context():
    """Test ProductFinderAgent uses memory context"""
    agent = ProductFinderAgent()
    
    # Mock the product service search
    with patch.object(agent.product_service, 'search_products') as mock_search:
        mock_search.return_value = [
            {"name": "Wireless Headphones", "price": 99.99, "category": "Electronics"}
        ]
        
        # Mock the query optimizer
        with patch.object(agent, 'query_optimizer') as mock_optimizer:
            mock_result = type('obj', (object,), {'search_terms': 'headphones'})
            mock_optimizer.return_value = mock_result
            
            result = await agent.process(
                user_query="I need headphones",
                memory_context="User previously bought Sony headphones and liked bass-heavy sound"
            )
            
            # Verify memory context was used in query optimization
            mock_optimizer.assert_called_once()
            call_args = mock_optimizer.call_args[1]['user_query']
            assert "User previously bought Sony headphones" in call_args

@pytest.mark.asyncio
async def test_sales_executive_with_memory_context():
    """Test SalesExecutiveAgent uses memory context"""
    agent = SalesExecutiveAgent()
    
    # Mock the product service
    with patch.object(agent.product_svc, 'generate_short_text') as mock_llm:
        mock_llm.return_value = '{"pitch": "Based on your history", "recommendations": ["Premium Headphones"]}'
        
        with patch.object(agent.product_svc, 'search_products') as mock_search:
            mock_search.return_value = [
                {"name": "Premium Headphones", "price": 199.99, "image": "test.jpg"}
            ]
            
            result = await agent.process(
                query="I want new headphones",
                user_id="test_user",
                memory_context="User bought wireless headphones before, prefers noise cancelling"
            )
            
            # Verify memory context was included in LLM prompt
            mock_llm.assert_called_once()
            prompt = mock_llm.call_args[1]['prompt']
            assert "User bought wireless headphones before" in prompt
            assert result["pitch"] == "Based on your history"

@pytest.mark.asyncio
async def test_agent_without_memory_context():
    """Test agents work without memory context"""
    agent = ProductFinderAgent()
    
    with patch.object(agent.product_service, 'search_products') as mock_search:
        mock_search.return_value = []
        
        with patch.object(agent, 'query_optimizer') as mock_optimizer:
            mock_result = type('obj', (object,), {'search_terms': 'headphones'})
            mock_optimizer.return_value = mock_result
            
            result = await agent.process(
                user_query="I need headphones",
                memory_context=""  # Empty memory context
            )
            
            # Should still work without memory
            assert isinstance(result, str)
            mock_optimizer.assert_called_once()

@pytest.mark.asyncio
async def test_multilingual_agent_passes_memory():
    """Test MultilingualAgent passes memory context to sub-agents"""
    from app.agents.multilingual_agent import MultilingualAgent
    
    agent = MultilingualAgent()
    
    # Mock the language processor
    with patch.object(agent, 'language_processor') as mock_lang:
        mock_result = type('obj', (object,), {
            'detected_language': 'en',
            'english_query': 'I need headphones'
        })
        mock_lang.return_value = mock_result
        
        # Mock the product finder agent
        with patch.object(agent.agents['product_finder'], 'process') as mock_process:
            mock_process.return_value = "Found headphones"
            
            context = {
                'memory_context': 'User likes wireless products',
                'conversation_history': []
            }
            
            await agent.process("I need headphones", "product_finder", context)
            
            # Verify memory context was passed to sub-agent
            mock_process.assert_called_once()
            call_kwargs = mock_process.call_args[1]
            assert call_kwargs['memory_context'] == 'User likes wireless products'