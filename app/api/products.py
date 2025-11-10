from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any
from app.services.product_service import ProductService
import traceback

router = APIRouter()

@router.get("/search")
async def search_products(
    q: str = Query(..., description="Search query"),
    site_url: str = Query(None, description="Site URL for tenant identification"),
    limit: int = Query(10, ge=1, le=50),
    no_cache: bool = Query(False, description="Skip cache"),
    on_sale: bool = Query(False, description="Filter products on sale")
) -> List[Dict[str, Any]]:
    """Search products with Redis caching and sale filtering"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        
        if on_sale:
            # Search for products on sale using Elasticsearch
            from app.services.elasticsearch_service import ElasticsearchService
            es_service = ElasticsearchService()
            
            query = {
                "bool": {
                    "must": [
                        {"range": {"sale_price": {"gt": 0}}},
                        {"script": {"script": "doc['sale_price'].value < doc['regular_price'].value"}}
                    ]
                }
            }
            
            if q and q.strip():
                query["bool"]["must"].append({
                    "multi_match": {
                        "query": q,
                        "fields": ["name^2", "description", "category", "tags", "brands"]
                    }
                })
            
            response = await es_service.es.search(
                index="products",
                body={"query": query, "size": limit}
            )
            
            results = []
            for hit in response["hits"]["hits"]:
                product = hit["_source"]
                product["id"] = hit["_id"]
                results.append(product)
            
            return results
        else:
            results = await product_service.search_products(q, limit, use_cache=not no_cache)
            return results
    except Exception as e:
        print(f"Search endpoint error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return []

@router.post("/refresh")
async def refresh_products(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Refresh products from endpoint with error handling"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        await product_service.fetch_and_index_products()
        return {"message": "Products refreshed successfully"}
    except Exception as e:
        print(f"Refresh endpoint error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error refreshing products: {str(e)}")
    

@router.post("/refresh-categories")
async def refresh_categories(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Refresh categories from endpoint with error handling"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        await product_service.fetch_and_index_categories()
        return {"message": "Categories refreshed successfully"}
    except Exception as e:
        print(f"Category refresh endpoint error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Error refreshing categories: {str(e)}")

@router.post("/refresh-all")
# async def refresh_everything():
#     """Refresh both products and categories"""
#     try:
#         product_service = ProductService()
#         await product_service.fetch_and_index_products()
#         await product_service.fetch_and_index_categories()
#         return {"message": "Products and categories refreshed successfully"}
#     except Exception as e:
#         print(f"Full refresh error: {e}")
#         raise HTTPException(status_code=500, detail=f"Error refreshing: {str(e)}")

async def refresh_everything(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Refresh both products, categories and coupons"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        coupon_service = service_manager.get_coupon_service(site_url)
        
        await product_service.fetch_and_index_products()
        await product_service.fetch_and_index_categories()
        coupon_count = await coupon_service.refresh_coupons()

        return {
            "message": "Products, categories and coupons refreshed successfully",
            "coupons_indexed": coupon_count
        }
    except Exception as e:
        print(f"Full refresh error: {e}")
        raise HTTPException(status_code=500, detail=f"Error refreshing: {str(e)}")

