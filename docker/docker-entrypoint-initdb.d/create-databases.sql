-- skylines database is created by POSTGRES_DB; just ensure extensions exist
\connect skylines;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_raster;
CREATE EXTENSION IF NOT EXISTS fuzzystrmatch;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Create test database if it doesn't exist
SELECT 'CREATE DATABASE skylines_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'skylines_test')\gexec

\connect skylines_test;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_raster;
CREATE EXTENSION IF NOT EXISTS fuzzystrmatch;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
