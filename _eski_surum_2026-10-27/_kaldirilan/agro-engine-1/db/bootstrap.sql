-- agro-engine veritabanı hazırlığı: yönetici (superuser) olarak BİR KEZ çalıştırılır.
--
--   psql -U postgres -d agro -f db/bootstrap.sql
--
-- Sonra parolaları ver:
--   ALTER ROLE agro_owner  PASSWORD '...';   -- Flyway (Spring açılışında migration çalıştırır)
--   ALTER ROLE agro_app    PASSWORD '...';   -- Spring uygulaması
--   ALTER ROLE agro_engine PASSWORD '...';   -- Python worker
--
-- Tabloları Flyway agro_owner olarak oluşturur. Aşağıdaki varsayılan yetkiler sayesinde
-- ileride eklenen her tablo da otomatik olarak doğru role açılır: Spring app şemasına
-- yazar ve engine şemasını okur; Python tersini yapar.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- sezon çakışma kısıtı için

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
-- Flyway kendi geçmiş tablosunu (flyway_schema_history) public şemasında tutar
GRANT CREATE ON SCHEMA public TO agro_owner;

-- Spring: app şemasında her şey, engine şemasını yalnızca okur
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agro_app;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO agro_app;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT SELECT ON TABLES TO agro_app;

-- Python: engine şemasında her şey, app şemasını yalnızca okur
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO agro_engine;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA engine
    GRANT USAGE, SELECT ON SEQUENCES TO agro_engine;
ALTER DEFAULT PRIVILEGES FOR ROLE agro_owner IN SCHEMA app
    GRANT SELECT ON TABLES TO agro_engine;
