from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

router = APIRouter()

class CouponResponse(BaseModel):
    code: str
    amount_numeric: float
    discount_type: str
    description: Optional[str] = ""
    active_bool: bool
    minimum_amount: Optional[float] = None
    date_expires_epoch: Optional[int] = None

@router.get("/", response_model=List[CouponResponse])
async def get_coupons(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Get all coupons for a specific tenant"""
    try:
        from app.services.service_manager import service_manager
        coupon_service = service_manager.get_coupon_service(site_url)
        
        # Get all coupons from ES
        q = {"query": {"match_all": {}}, "size": 100}
        result = await coupon_service.es.search(index=coupon_service.index, body=q)
        coupons = [hit["_source"] for hit in result.get("hits", {}).get("hits", [])]
        
        return [
            CouponResponse(
                code=coupon.get('code', ''),
                amount_numeric=coupon.get('amount_numeric', 0.0),
                discount_type=coupon.get('discount_type', 'fixed_cart'),
                description=coupon.get('description', ''),
                active_bool=coupon.get('active_bool', False),
                minimum_amount=coupon.get('minimum_amount'),
                date_expires_epoch=coupon.get('date_expires_epoch')
            )
            for coupon in coupons
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching coupons: {str(e)}")

@router.post("/refresh")
async def refresh_coupons(site_url: str = Query(..., description="Site URL for tenant identification")):
    """Refresh coupons from WooCommerce for a specific tenant"""
    try:
        from app.services.service_manager import service_manager
        coupon_service = service_manager.get_coupon_service(site_url)
        
        count = await coupon_service.refresh_coupons()
        return {"message": f"Successfully refreshed {count} coupons", "count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error refreshing coupons: {str(e)}")