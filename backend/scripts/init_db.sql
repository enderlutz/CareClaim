-- ARIA Database Initialization
-- Runs once on first postgres container start (docker-entrypoint-initdb.d)
-- Extensions required before Alembic migrations run

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";
