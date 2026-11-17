-- agro-engine database preparation: runs ONCE as the administrator (superuser).
-- In development docker compose runs it itself on first start (docker/initdb).
-- Sunucuda: psql -U postgres -d agro -f 01-bootstrap.sql, sonra 02-passwords.sh'deki
-- ALTER ROLE ... PASSWORD commands.
--
-- Flyway creates the tables as agro_owner. Thanks to the default grants below
-- every table added later is also automatically opened to the right role: Spring (agro_app) writes to the app
-- schema and reads the engine schema; the Python worker (agro_engine) does the opposite.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- for the season overlap constraint

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_owner') THEN
        CREATE ROLE agro_owner LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_app') THEN
        CREATE ROLE agro_app LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_engine') THEN
        CREATE ROLE agro_engine LOGIN;
    END IF;
END $$;
ALTER ROLE agro_owner LOGIN;
ALTER ROLE agro_app LOGIN;
ALTER ROLE agro_engine LOGIN;

CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION agro_owner;
CREATE SCHEMA IF NOT EXISTS engine AUTHORIZATION agro_owner;
GRANT USAGE ON SCHEMA app, engine TO agro_app, agro_engine;
-- Flyway keeps its own history table (flyway_schema_history) in the public schema
GRANT CREATE ON SCHEMA public TO agro_owner;

-- Spring: everything in the app schema, read-only on the engine schema
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agro_app;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO agro_app;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT SELECT ON TABLES TO agro_app;

-- Python: everything in the engine schema, read-only on the app schema
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agro_engine;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT USAGE, SELECT ON SEQUENCES TO agro_engine;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT SELECT ON TABLES TO agro_engine;
