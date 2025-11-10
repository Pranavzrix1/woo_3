# app/core/tenant_config.py
from typing import Dict, Any, Optional
from urllib.parse import urlparse

class TenantConfig:
    """Tenant-specific configuration for branding, pitch style, and business context"""
    
    DEFAULT_CONFIG = {
        "brand_voice": "friendly",
        "business_type": "general",
        "target_audience": "general",
        "pitch_style": "helpful",
        "currency": "USD",
        "fallback_pitch": "Check out these great products!",
        "welcome_message": "Hello! I'm your AI shopping assistant. How can I help you today?"
    }
    
    # Dynamic domain configurations - loaded from database
    DOMAIN_CONFIGS = {}
    
    @classmethod
    def get_config(cls, site_url: str) -> Dict[str, Any]:
        """Get tenant-specific configuration from database or default"""
        try:
            # Try to get config from database first
            config = cls._get_config_from_db(site_url)
            if config:
                return config
            
            # Fallback to intelligent defaults based on domain analysis
            return cls._analyze_domain_for_config(site_url)
            
        except Exception:
            return cls.DEFAULT_CONFIG.copy()
    
    @classmethod
    def _get_config_from_db(cls, site_url: str) -> Optional[Dict[str, Any]]:
        """Get tenant config from database"""
        try:
            import psycopg2
            from app.services.database_service import get_db_url
            
            conn = psycopg2.connect(get_db_url())
            cur = conn.cursor()
            
            cur.execute("""
                SELECT brand_voice, business_type, target_audience, pitch_style, 
                       currency, fallback_pitch, welcome_message, keywords, config_json
                FROM tenant_configs WHERE site_url = %s
            """, (site_url,))
            
            result = cur.fetchone()
            cur.close()
            conn.close()
            
            if result:
                config = cls.DEFAULT_CONFIG.copy()
                config.update({
                    "brand_voice": result[0] or config["brand_voice"],
                    "business_type": result[1] or config["business_type"],
                    "target_audience": result[2] or config["target_audience"],
                    "pitch_style": result[3] or config["pitch_style"],
                    "currency": result[4] or config["currency"],
                    "fallback_pitch": result[5] or config["fallback_pitch"],
                    "welcome_message": result[6] or config["welcome_message"],
                    "keywords": result[7] or [],
                })
                
                # Merge additional JSON config if present
                if result[8]:
                    config.update(result[8])
                
                return config
            
            return None
            
        except Exception:
            return None
    
    @classmethod
    def _analyze_domain_for_config(cls, site_url: str) -> Dict[str, Any]:
        """Analyze domain to guess appropriate configuration"""
        config = cls.DEFAULT_CONFIG.copy()
        
        try:
            domain = urlparse(site_url).netloc.lower()
            
            # Gaming keywords
            if any(word in domain for word in ['game', 'gaming', 'gamer', 'esport', 'play']):
                config.update({
                    "brand_voice": "energetic",
                    "business_type": "gaming",
                    "target_audience": "gamers",
                    "pitch_style": "exciting",
                    "fallback_pitch": "Level up your experience with these awesome products!",
                    "welcome_message": "Hey! Ready to find some epic gear? What are you looking for?",
                    "keywords": ["awesome", "epic", "gear", "pro", "gaming"]
                })
            
            # Fashion keywords
            elif any(word in domain for word in ['fashion', 'style', 'clothing', 'apparel', 'boutique']):
                config.update({
                    "brand_voice": "sophisticated",
                    "business_type": "fashion",
                    "target_audience": "fashion_conscious",
                    "pitch_style": "elegant",
                    "fallback_pitch": "Discover these elegant pieces perfect for your style!",
                    "welcome_message": "Welcome! Let me help you find the perfect style.",
                    "keywords": ["elegant", "stylish", "perfect", "collection", "trendy"]
                })
            
            # Tech keywords
            elif any(word in domain for word in ['tech', 'technology', 'gadget', 'electronic', 'digital']):
                config.update({
                    "brand_voice": "professional",
                    "business_type": "technology",
                    "target_audience": "tech_enthusiasts",
                    "pitch_style": "informative",
                    "fallback_pitch": "Explore these cutting-edge tech solutions!",
                    "welcome_message": "Hi! I'm here to help you find the latest tech products.",
                    "keywords": ["cutting-edge", "innovative", "advanced", "tech", "latest"]
                })
            
            return config
            
        except Exception:
            return config
    
    @classmethod
    def get_pitch_context(cls, site_url: str) -> str:
        """Get pitch context string for LLM prompts"""
        config = cls.get_config(site_url)
        
        context_parts = [
            f"Brand voice: {config['brand_voice']}",
            f"Business type: {config['business_type']}",
            f"Target audience: {config['target_audience']}",
            f"Pitch style: {config['pitch_style']}"
        ]
        
        if config.get('keywords'):
            context_parts.append(f"Preferred keywords: {', '.join(config['keywords'])}")
        
        return " | ".join(context_parts)
    
    @classmethod
    def get_fallback_pitch(cls, site_url: str, filters: Dict[str, Any] = None) -> str:
        """Get tenant-specific fallback pitch"""
        config = cls.get_config(site_url)
        
        if filters:
            if filters.get('max_price'):
                if config['business_type'] == 'gaming':
                    return f"Epic gaming gear under ${filters['max_price']}!"
                elif config['business_type'] == 'fashion':
                    return f"Stylish pieces under ${filters['max_price']} for you!"
                elif config['business_type'] == 'technology':
                    return f"Advanced tech solutions under ${filters['max_price']}!"
            
            if filters.get('featured'):
                if config['business_type'] == 'gaming':
                    return "Check out our most popular gaming products!"
                elif config['business_type'] == 'fashion':
                    return "Discover our featured fashion collection!"
                elif config['business_type'] == 'technology':
                    return "Explore our top-rated tech products!"
        
        return config['fallback_pitch']