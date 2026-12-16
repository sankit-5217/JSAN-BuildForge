-- BuildForge Database Initialization
-- Run as superuser (postgres)

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- Create application user if not exists
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'buildforge') THEN
        CREATE ROLE buildforge WITH LOGIN PASSWORD 'buildforge';
    END IF;
END
$$;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE buildforge TO buildforge;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO buildforge;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO buildforge;
GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO buildforge;

-- Set default privileges for future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO buildforge;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO buildforge;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO buildforge;

-- Create schema for application
CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION buildforge;

-- Set search path
ALTER DATABASE buildforge SET search_path TO app, public;