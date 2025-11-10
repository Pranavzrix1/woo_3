from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Database Configuration
    database_url: str
    
    # Service URLs
    redis_url: str
    elasticsearch_url: str
    ollama_url: str
    
    # API Keys
    openai_api_key: str
    
    # External Services - Now dynamic per tenant
    # product_endpoint and base_product_url are constructed dynamically
    
    # AI Models
    openai_model: str
    ollama_embedding_model: str
    
    # Security
    webhook_secret: str
    
    # Elasticsearch Indexes
    coupon_index: str
    product_index: str
    
    # App Settings
    coupon_sync_on_start: bool
    
    class Config:
        env_file = ".env"
        extra = "allow"
        arbitrary_types_allowed = True

settings = Settings()