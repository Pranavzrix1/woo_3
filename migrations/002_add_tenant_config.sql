-- Migration: Add tenant configuration support
-- Run this to add tenant-specific configuration storage

-- 1. Create tenant_configs table for storing tenant-specific settings
CREATE TABLE IF NOT EXISTS tenant_configs (
    id SERIAL PRIMARY KEY,
    site_url VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(100) NOT NULL,
    brand_voice VARCHAR(50) DEFAULT 'friendly',
    business_type VARCHAR(50) DEFAULT 'general',
    target_audience VARCHAR(50) DEFAULT 'general',
    pitch_style VARCHAR(50) DEFAULT 'helpful',
    currency VARCHAR(10) DEFAULT 'USD',
    fallback_pitch TEXT,
    welcome_message TEXT,
    keywords TEXT[], -- Array of preferred keywords
    config_json JSONB, -- Additional configuration as JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (site_url) REFERENCES tenants(site_url) ON DELETE CASCADE
);

-- 2. Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_tenant_configs_site_url ON tenant_configs(site_url);
CREATE INDEX IF NOT EXISTS idx_tenant_configs_tenant_id ON tenant_configs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_tenant_configs_business_type ON tenant_configs(business_type);

-- 3. Add trigger to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_tenant_config_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_tenant_config_updated_at
    BEFORE UPDATE ON tenant_configs
    FOR EACH ROW
    EXECUTE FUNCTION update_tenant_config_updated_at();

-- 4. Default configurations will be created dynamically based on domain analysis
-- No hardcoded tenant configurations needed