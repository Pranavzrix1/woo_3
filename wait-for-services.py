#!/usr/bin/env python3
import asyncio
import aiohttp
import asyncpg
import redis.asyncio as redis
import sys
import os
import json
from urllib.parse import urlparse

# async def wait_for_elasticsearch(url: str, max_wait: int = 60):
#     """Wait for Elasticsearch to be ready"""
#     print(f"Waiting for Elasticsearch at {url}...")
#     start_time = asyncio.get_event_loop().time()
    
#     while True:
#         try:
#             async with aiohttp.ClientSession() as session:
#                 async with session.get(f"{url}/_cluster/health?wait_for_status=yellow&timeout=5s") as resp:
#                     if resp.status == 200:
#                         data = await resp.json()
#                         if data.get('status') in ['yellow', 'green']:
#                             print("✅ Elasticsearch is ready!")
#                             return True
#         except Exception as e:
#             pass
        
#         if asyncio.get_event_loop().time() - start_time > max_wait:
#             print(f"❌ Elasticsearch not ready after {max_wait}s")
#             return False
        
#         await asyncio.sleep(2)

async def wait_for_elasticsearch(url: str, max_wait: int = 60):
    """Wait for Elasticsearch basic connectivity"""
    print(f"Waiting for Elasticsearch at {url}...")
    start_time = asyncio.get_event_loop().time()
    
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    if resp.status == 200:
                        print("✅ Elasticsearch is ready!")
                        return True
        except Exception:
            pass
        
        if asyncio.get_event_loop().time() - start_time > max_wait:
            print(f"❌ Elasticsearch not ready after {max_wait}s")
            return False
        
        await asyncio.sleep(2)


async def wait_for_postgres(url: str, max_wait: int = 30):
    """Wait for PostgreSQL to be ready"""
    print(f"Waiting for PostgreSQL...")
    start_time = asyncio.get_event_loop().time()
    
    while True:
        try:
            conn = await asyncpg.connect(url)
            await conn.close()
            print("✅ PostgreSQL is ready!")
            return True
        except Exception:
            pass
        
        if asyncio.get_event_loop().time() - start_time > max_wait:
            print(f"❌ PostgreSQL not ready after {max_wait}s")
            return False
        
        await asyncio.sleep(1)

async def wait_for_redis(url: str, max_wait: int = 30):
    """Wait for Redis to be ready"""
    print(f"Waiting for Redis...")
    start_time = asyncio.get_event_loop().time()
    
    while True:
        try:
            r = redis.from_url(url)
            await r.ping()
            await r.aclose()
            print("✅ Redis is ready!")
            return True
        except Exception:
            pass
        
        if asyncio.get_event_loop().time() - start_time > max_wait:
            print(f"❌ Redis not ready after {max_wait}s")
            return False
        
        await asyncio.sleep(1)

async def check_ollama_model(url: str, model_name: str = "mxbai-embed-large:335m"):
    """Check if required model exists, pull if not"""
    print(f"🔍 Checking for model: {model_name}")
    
    try:
        async with aiohttp.ClientSession() as session:
            # Check if model exists
            async with session.get(f"{url}/api/tags") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    models = [model['name'] for model in data.get('models', [])]
                    
                    if model_name in models:
                        print(f"✅ Model {model_name} found!")
                        return True
                    
                    print(f"⚠️ Model {model_name} not found. Pulling...")
                    
                    # Pull the model
                    pull_data = {"name": model_name}
                    async with session.post(f"{url}/api/pull", json=pull_data) as pull_resp:
                        if pull_resp.status == 200:
                            print(f"📥 Pulling {model_name}... (this may take a while)")
                            
                            # Stream the response to show progress
                            async for line in pull_resp.content:
                                if line:
                                    try:
                                        progress = json.loads(line.decode())
                                        if 'status' in progress:
                                            if progress['status'] == 'success':
                                                print(f"✅ Model {model_name} pulled successfully!")
                                                return True
                                            elif 'completed' in progress and 'total' in progress:
                                                percent = (progress['completed'] / progress['total']) * 100
                                                print(f"📥 Progress: {percent:.1f}%", end='\r')
                                    except json.JSONDecodeError:
                                        continue
                        else:
                            print(f"❌ Failed to pull model {model_name}")
                            return False
    except Exception as e:
        print(f"❌ Error checking/pulling model: {e}")
        return False
    
    return False

async def wait_for_ollama_with_model(url: str, max_wait: int = 300):
    """Wait for Ollama to be ready and ensure model is available"""
    print(f"Waiting for Ollama at {url}...")
    start_time = asyncio.get_event_loop().time()
    
    # First wait for Ollama service
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{url}/api/tags") as resp:
                    if resp.status == 200:
                        print("✅ Ollama service is ready!")
                        break
        except Exception:
            pass
        
        if asyncio.get_event_loop().time() - start_time > 60:
            print(f"❌ Ollama service not ready after 60s")
            return False
        
        await asyncio.sleep(2)
    
    # Then check/pull model
    model_name = os.getenv("OLLAMA_EMBEDDING_MODEL", "mxbai-embed-large:335m")
    model_ready = await check_ollama_model(url, model_name)
    
    if model_ready:
        print("✅ Ollama is ready with required model!")
        return True
    else:
        print("❌ Failed to ensure model availability")
        return False

async def main():
    """Wait for all services to be ready"""
    print("🚀 Waiting for services to be ready...")
    
    # Get URLs from environment
    es_url = os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200")
    db_url = os.getenv("DATABASE_URL", "postgresql://postgres:password@postgres:5432/aiproducts")
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
    ollama_url = os.getenv("OLLAMA_URL", "http://ollama:11434")
    
    # Wait for all services
    tasks = [
        wait_for_elasticsearch(es_url),
        wait_for_postgres(db_url),
        wait_for_redis(redis_url),
        wait_for_ollama_with_model(ollama_url)
    ]
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    if all(results):
        print("🎉 All services are ready!")
        return 0
    else:
        print("❌ Some services failed to start")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)



# #!/usr/bin/env python3
# import asyncio
# import aiohttp
# import asyncpg
# import redis.asyncio as redis
# import sys
# import os
# from urllib.parse import urlparse

# async def wait_for_elasticsearch(url: str, max_wait: int = 60):
#     """Wait for Elasticsearch to be ready"""
#     print(f"Waiting for Elasticsearch at {url}...")
#     start_time = asyncio.get_event_loop().time()
    
#     while True:
#         try:
#             async with aiohttp.ClientSession() as session:
#                 async with session.get(f"{url}/_cluster/health?wait_for_status=yellow&timeout=5s") as resp:
#                     if resp.status == 200:
#                         data = await resp.json()
#                         if data.get('status') in ['yellow', 'green']:
#                             print("✅ Elasticsearch is ready!")
#                             return True
#         except Exception as e:
#             pass
        
#         if asyncio.get_event_loop().time() - start_time > max_wait:
#             print(f"❌ Elasticsearch not ready after {max_wait}s")
#             return False
        
#         await asyncio.sleep(2)

# async def wait_for_postgres(url: str, max_wait: int = 30):
#     """Wait for PostgreSQL to be ready"""
#     print(f"Waiting for PostgreSQL...")
#     start_time = asyncio.get_event_loop().time()
    
#     while True:
#         try:
#             conn = await asyncpg.connect(url)
#             await conn.close()
#             print("✅ PostgreSQL is ready!")
#             return True
#         except Exception:
#             pass
        
#         if asyncio.get_event_loop().time() - start_time > max_wait:
#             print(f"❌ PostgreSQL not ready after {max_wait}s")
#             return False
        
#         await asyncio.sleep(1)

# async def wait_for_redis(url: str, max_wait: int = 30):
#     """Wait for Redis to be ready"""
#     print(f"Waiting for Redis...")
#     start_time = asyncio.get_event_loop().time()
    
#     while True:
#         try:
#             r = redis.from_url(url)
#             await r.ping()
#             await r.aclose()  # Use aclose() instead of close()
#             print("✅ Redis is ready!")
#             return True
#         except Exception:
#             pass
        
#         if asyncio.get_event_loop().time() - start_time > max_wait:
#             print(f"❌ Redis not ready after {max_wait}s")
#             return False
        
#         await asyncio.sleep(1)

# async def wait_for_ollama(url: str, max_wait: int = 60):
#     """Wait for Ollama to be ready"""
#     print(f"Waiting for Ollama at {url}...")
#     start_time = asyncio.get_event_loop().time()
    
#     while True:
#         try:
#             async with aiohttp.ClientSession() as session:
#                 async with session.get(f"{url}/api/tags") as resp:
#                     if resp.status == 200:
#                         print("✅ Ollama is ready!")
#                         return True
#         except Exception:
#             pass
        
#         if asyncio.get_event_loop().time() - start_time > max_wait:
#             print(f"❌ Ollama not ready after {max_wait}s")
#             return False
        
#         await asyncio.sleep(2)

# async def main():
#     """Wait for all services to be ready"""
#     print("🚀 Waiting for services to be ready...")
    
#     # Get URLs from environment
#     es_url = os.getenv("ELASTICSEARCH_URL", "http://elasticsearch:9200")
#     db_url = os.getenv("DATABASE_URL", "postgresql://postgres:password@postgres:5432/aiproducts")
#     redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
#     ollama_url = os.getenv("OLLAMA_URL", "http://ollama:11434")
    
#     # Wait for all services
#     tasks = [
#         wait_for_elasticsearch(es_url),
#         wait_for_postgres(db_url),
#         wait_for_redis(redis_url),
#         wait_for_ollama(ollama_url)
#     ]
    
#     results = await asyncio.gather(*tasks, return_exceptions=True)
    
#     if all(results):
#         print("🎉 All services are ready!")
#         return 0
#     else:
#         print("❌ Some services failed to start")
#         return 1

# if __name__ == "__main__":
#     exit_code = asyncio.run(main())
#     sys.exit(exit_code)