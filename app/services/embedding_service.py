import httpx
from typing import List
from app.config import settings

class EmbeddingService:
    def __init__(self):
        self.ollama_url = settings.ollama_url
    
    async def get_embedding(self, text: str) -> List[float]:
        """Get embedding from Ollama"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[EMBEDDING_SERVICE] Getting embedding for text: '{text[:100]}...'")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                logger.info(f"[EMBEDDING_SERVICE] Calling Ollama at {self.ollama_url}")
                
                response = await client.post(
                    f"{self.ollama_url}/api/embeddings",
                    json={
                        "model": settings.ollama_embedding_model,
                        "prompt": text
                    }
                )
                
                logger.info(f"[EMBEDDING_SERVICE] Ollama response status: {response.status_code}")
                
                if response.status_code == 200:
                    result = response.json()["embedding"]
                    logger.info(f"[EMBEDDING_SERVICE] Got embedding vector of length: {len(result)}")
                    
                    # Check for zero vector
                    non_zero_count = sum(1 for x in result if abs(x) > 1e-10)
                    logger.info(f"[EMBEDDING_SERVICE] Non-zero elements: {non_zero_count}/{len(result)}")
                    
                    if non_zero_count == 0:
                        logger.error(f"[EMBEDDING_SERVICE] WARNING: Got zero vector from Ollama!")
                    
                    return result
                else:
                    logger.error(f"[EMBEDDING_SERVICE] Ollama error: {response.status_code} - {response.text}")
                    logger.warning(f"[EMBEDDING_SERVICE] Returning zero vector fallback")
                    return [0.0] * 1024  # Return zero vector as fallback
                    
            except Exception as e:
                logger.exception(f"[EMBEDDING_SERVICE] Exception getting embedding: {e}")
                logger.warning(f"[EMBEDDING_SERVICE] Returning zero vector fallback")
                return [0.0] * 1024
