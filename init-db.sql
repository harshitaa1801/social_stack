-- This script runs only if the database doesn't exist yet

-- The user and database should already be created by POSTGRES_USER and POSTGRES_DB
-- This script is just to ensure proper permissions

-- Grant all privileges on database to user
GRANT ALL PRIVILEGES ON DATABASE convoboost TO convoboost;

-- Set default privileges for future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO convoboost;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO convoboost;
