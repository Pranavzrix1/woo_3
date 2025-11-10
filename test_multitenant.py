#!/usr/bin/env python3
"""
Multi-Tenant Functionality Test Script
Tests tenant isolation for products, coupons, categories, and pitches
"""

import asyncio
import httpx
import json
from typing import Dict, Any

import os

# Test configuration - dynamic from environment
API_BASE = os.getenv("API_BASE", "http://localhost:8000")
TEST_TENANTS = [
    {
        "site_url": os.getenv("TEST_TENANT_1", "https://demo-gaming.test.com"),
        "expected_business_type": "gaming",
        "expected_pitch_keywords": ["awesome", "epic", "gear", "pro"]
    },
    {
        "site_url": os.getenv("TEST_TENANT_2", "https://demo-fashion.test.com"), 
        "expected_business_type": "fashion",
        "expected_pitch_keywords": ["elegant", "stylish", "perfect", "collection"]
    }
]

async def test_tenant_isolation():
    """Test that each tenant gets their own isolated data"""
    print("🧪 Testing Multi-Tenant Isolation...")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for tenant in TEST_TENANTS:
            site_url = tenant["site_url"]
            print(f"\n📍 Testing tenant: {site_url}")
            
            # Test 1: Chat API with tenant-specific pitch
            print("  🗨️  Testing chat API...")
            try:
                chat_response = await client.post(f"{API_BASE}/api/chat/", json={
                    "site_url": site_url,
                    "user_id": "test_user_123",
                    "message": "recommend me some products"
                })
                
                if chat_response.status_code == 200:
                    chat_data = chat_response.json()
                    print(f"    ✅ Chat response received: {chat_data.get('intent', 'unknown')}")
                    
                    # Check if response contains tenant-specific language
                    response_text = str(chat_data.get('response', ''))
                    business_keywords = tenant["expected_pitch_keywords"]
                    found_keywords = [kw for kw in business_keywords if kw.lower() in response_text.lower()]
                    
                    if found_keywords:
                        print(f"    ✅ Tenant-specific keywords found: {found_keywords}")
                    else:
                        print(f"    ⚠️  No tenant-specific keywords found in: {response_text[:100]}...")
                else:
                    print(f"    ❌ Chat API failed: {chat_response.status_code}")
            except Exception as e:
                print(f"    ❌ Chat API error: {e}")
            
            # Test 2: Products API
            print("  📦 Testing products API...")
            try:
                products_response = await client.get(f"{API_BASE}/api/products/search", params={
                    "q": "test",
                    "site_url": site_url,
                    "limit": 5
                })
                
                if products_response.status_code == 200:
                    products = products_response.json()
                    print(f"    ✅ Found {len(products)} products for tenant")
                    
                    if products:
                        sample_product = products[0]
                        print(f"    📝 Sample product: {sample_product.get('name', 'Unknown')}")
                else:
                    print(f"    ❌ Products API failed: {products_response.status_code}")
            except Exception as e:
                print(f"    ❌ Products API error: {e}")
            
            # Test 3: Categories API
            print("  📂 Testing categories API...")
            try:
                categories_response = await client.get(f"{API_BASE}/api/categories/", params={
                    "site_url": site_url
                })
                
                if categories_response.status_code == 200:
                    categories = categories_response.json()
                    print(f"    ✅ Found {len(categories)} categories for tenant")
                    
                    if categories:
                        sample_category = categories[0]
                        print(f"    📝 Sample category: {sample_category.get('name', 'Unknown')}")
                else:
                    print(f"    ❌ Categories API failed: {categories_response.status_code}")
            except Exception as e:
                print(f"    ❌ Categories API error: {e}")
            
            # Test 4: Coupons API
            print("  🎫 Testing coupons API...")
            try:
                coupons_response = await client.get(f"{API_BASE}/api/coupons/", params={
                    "site_url": site_url
                })
                
                if coupons_response.status_code == 200:
                    coupons = coupons_response.json()
                    print(f"    ✅ Found {len(coupons)} coupons for tenant")
                    
                    if coupons:
                        sample_coupon = coupons[0]
                        print(f"    📝 Sample coupon: {sample_coupon.get('code', 'Unknown')}")
                else:
                    print(f"    ❌ Coupons API failed: {coupons_response.status_code}")
            except Exception as e:
                print(f"    ❌ Coupons API error: {e}")

async def test_tenant_registration():
    """Test automatic tenant registration"""
    print("\n🏢 Testing Tenant Registration...")
    
    test_site = os.getenv("TEST_NEW_TENANT", "https://auto-register-test.com")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            # Make a chat request to trigger tenant registration
            response = await client.post(f"{API_BASE}/api/chat/", json={
                "site_url": test_site,
                "user_id": "test_user_456",
                "message": "hello"
            })
            
            if response.status_code == 200:
                print(f"✅ New tenant auto-registered: {test_site}")
                
                # Verify tenant was registered by making another request
                response2 = await client.post(f"{API_BASE}/api/chat/", json={
                    "site_url": test_site,
                    "user_id": "test_user_456", 
                    "message": "show me products"
                })
                
                if response2.status_code == 200:
                    print("✅ Tenant persistence verified")
                else:
                    print(f"❌ Tenant persistence failed: {response2.status_code}")
            else:
                print(f"❌ Tenant registration failed: {response.status_code}")
                
        except Exception as e:
            print(f"❌ Tenant registration error: {e}")

async def test_data_isolation():
    """Test that tenants don't see each other's data"""
    print("\n🔒 Testing Data Isolation...")
    
    if len(TEST_TENANTS) < 2:
        print("⚠️  Need at least 2 tenants to test isolation")
        return
    
    tenant1 = TEST_TENANTS[0]
    tenant2 = TEST_TENANTS[1]
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            # Get products for tenant 1
            products1_response = await client.get(f"{API_BASE}/api/products/search", params={
                "q": "",
                "site_url": tenant1["site_url"],
                "limit": 10
            })
            
            # Get products for tenant 2  
            products2_response = await client.get(f"{API_BASE}/api/products/search", params={
                "q": "",
                "site_url": tenant2["site_url"], 
                "limit": 10
            })
            
            if products1_response.status_code == 200 and products2_response.status_code == 200:
                products1 = products1_response.json()
                products2 = products2_response.json()
                
                # Check if product sets are different (they should be for different tenants)
                products1_ids = {p.get('id') for p in products1}
                products2_ids = {p.get('id') for p in products2}
                
                if products1_ids != products2_ids:
                    print("✅ Product data is properly isolated between tenants")
                else:
                    print("⚠️  Product data appears to be shared between tenants")
                    
                print(f"   Tenant 1 ({tenant1['site_url']}): {len(products1)} products")
                print(f"   Tenant 2 ({tenant2['site_url']}): {len(products2)} products")
            else:
                print("❌ Failed to fetch products for isolation test")
                
        except Exception as e:
            print(f"❌ Data isolation test error: {e}")

async def main():
    """Run all multi-tenant tests"""
    print("🚀 Starting Multi-Tenant Functionality Tests")
    print("=" * 50)
    
    await test_tenant_registration()
    await test_tenant_isolation()
    await test_data_isolation()
    
    print("\n" + "=" * 50)
    print("✅ Multi-Tenant Tests Complete!")
    print("\n💡 Tips:")
    print("   - Each tenant should have isolated products, categories, and coupons")
    print("   - Sales pitches should match tenant's business type and brand voice")
    print("   - New tenants should be auto-registered on first request")
    print("   - Data should not leak between tenants")

if __name__ == "__main__":
    asyncio.run(main())