from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

router = APIRouter()

class CategoryResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str] = ""
    count: int = 0
    parent: int = 0

@router.get("/", response_model=List[CategoryResponse])
async def get_categories(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Get all categories for a specific tenant"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        
        categories = await product_service.search_categories("", limit=100)
        
        return [
            CategoryResponse(
                id=cat.get('id', 0),
                name=cat.get('name', ''),
                slug=cat.get('slug', ''),
                description=cat.get('description', ''),
                count=cat.get('count', 0),
                parent=cat.get('parent', 0)
            )
            for cat in categories
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching categories: {str(e)}")

@router.get("/{category_name}/products")
async def get_category_products(
    category_name: str,
    site_url: str = Query(..., description="Site URL for tenant identification"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100)
):
    """Get products for a specific category and tenant"""
    try:
        from app.services.service_manager import service_manager
        product_service = service_manager.get_product_service(site_url)
        
        # Search products by category
        products = await product_service.search_products(f"category:{category_name}", limit=limit * page)
        
        # Simple pagination
        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        paginated_products = products[start_idx:end_idx]
        
        return {
            "products": paginated_products,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": len(products),
                "has_more": end_idx < len(products)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching category products: {str(e)}")