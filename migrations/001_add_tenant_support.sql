-- Migration: Add tenant support to existing tables
-- Run this after backing up your database

-- 1. Create tenants registry table
CREATE TABLE IF NOT EXISTS tenants (
    id SERIAL PRIMARY KEY,
    site_url VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(100) NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_sync TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Add site_url to existing tables
ALTER TABLE chat_history ADD COLUMN IF NOT EXISTS site_url VARCHAR(255);
ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS site_url VARCHAR(255);

-- 3. Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_tenants_site_url ON tenants(site_url);
CREATE INDEX IF NOT EXISTS idx_tenants_tenant_id ON tenants(tenant_id);
CREATE INDEX IF NOT EXISTS idx_chat_history_site ON chat_history(site_url);
CREATE INDEX IF NOT EXISTS idx_sessions_site ON user_sessions(site_url);
CREATE INDEX IF NOT EXISTS idx_chat_history_site_user ON chat_history(site_url, user_id);

-- 4. Create user_memory table if it doesn't exist
CREATE TABLE IF NOT EXISTS user_memory (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    site_url VARCHAR(255),
    content TEXT NOT NULL,
    memory_type VARCHAR(50) DEFAULT 'general',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_memory_user ON user_memory(user_id);
CREATE INDEX IF NOT EXISTS idx_memory_site ON user_memory(site_url);
CREATE INDEX IF NOT EXISTS idx_memory_type ON user_memory(memory_type);