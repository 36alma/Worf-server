-- DB-szerepek szétválasztása. Futtatás superuserként, mentés után, leállított app mellett:
--   docker compose exec -T worf_db psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$DB_NAME" -v db="$DB_NAME" -f - < app/scripts/db_roles.sql
-- Utána \password a LOGIN szerepekre, majd .env: DB_USER=worf_app, DB_MIGRATOR_USER=worf_migrator és a jelszavaik.
-- Meglévő adatbázison (mentés után) és üres, új telepítésen is ugyanez fut, az első migráció ELŐTT.
-- A jelszavakat NEM ez a szkript állítja be: utána interaktívan \password worf_migrator, \password worf_app stb.
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;

DO $$ BEGIN
  IF current_setting('server_version_num')::int < 170000 THEN
    RAISE EXCEPTION 'PostgreSQL 17 vagy újabb kell (transaction_timeout)';
  END IF;
END $$;

CREATE ROLE worf_migrator     LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE worf_app          LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE worf_audit_reader LOGIN;
CREATE ROLE worf_audit_admin  LOGIN;
CREATE ROLE worf_audit_lookup LOGIN;
CREATE ROLE worf_sealer       LOGIN;
CREATE ROLE worf_verifier     LOGIN;
CREATE ROLE worf_maint        LOGIN;
CREATE ROLE worf_audit_owner  NOLOGIN;

-- alapból a PUBLIC csatlakozhat és TEMP táblát hozhat létre; frissített adatbázisban a public sémába is írhat
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
-- a public a migrátoré: auditjogú szerep ne érje el, különben a migrátor kódját futtathatná a saját jogával
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO worf_migrator, worf_app, worf_audit_reader, worf_audit_admin,
  worf_audit_lookup, worf_sealer, worf_verifier, worf_maint;
-- a migrációk kiterjesztést hoznak létre (uuid-ossp, unaccent, pg_trgm); ezek megbízhatók, ehhez elég a CREATE
GRANT CREATE, TEMPORARY ON DATABASE :"db" TO worf_migrator;
ALTER SCHEMA public OWNER TO worf_migrator;

-- új telepítésen még nincs meg; előre létrehozva az app ott sem kap rá írási jogot
CREATE TABLE IF NOT EXISTS public.alembic_version (
  version_num varchar(32) NOT NULL CONSTRAINT alembic_version_pkc PRIMARY KEY
);

DO $$
DECLARE r record;
BEGIN
  FOR r IN
    SELECT c.oid::regclass AS obj, c.relkind FROM pg_class c
    WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r','p','v','m','S','f')
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                      AND d.objid = c.oid AND d.deptype = 'e')
      -- oszlophoz kötött szekvencia a táblájával együtt vált tulajdonost, a partíció viszont NEM
      AND NOT (c.relkind = 'S' AND EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                      AND d.objid = c.oid AND d.deptype IN ('a','i')))
  LOOP
    EXECUTE format('ALTER %s %s OWNER TO worf_migrator',
      CASE r.relkind WHEN 'S' THEN 'SEQUENCE' WHEN 'v' THEN 'VIEW' WHEN 'f' THEN 'FOREIGN TABLE'
                     WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END, r.obj);
  END LOOP;
  FOR r IN SELECT t.oid::regtype AS obj FROM pg_type t
           WHERE t.typnamespace = 'public'::regnamespace
             AND (t.typtype IN ('e','d','r') OR (t.typtype = 'c' AND EXISTS
                  (SELECT 1 FROM pg_class c WHERE c.oid = t.typrelid AND c.relkind = 'c')))
             AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_type'::regclass
                             AND d.objid = t.oid AND d.deptype = 'e')
  LOOP
    EXECUTE format('ALTER TYPE %s OWNER TO worf_migrator', r.obj);
  END LOOP;
  FOR r IN SELECT p.oid::regprocedure AS obj FROM pg_proc p
           WHERE p.pronamespace = 'public'::regnamespace
             AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass
                             AND d.objid = p.oid AND d.deptype IN ('e','i'))
  LOOP
    EXECUTE format('ALTER ROUTINE %s OWNER TO worf_migrator', r.obj);
  END LOOP;
  -- ellenőrzés: ha bármi kimaradt, az egész visszagördül
  IF EXISTS (SELECT 1 FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace
               AND c.relkind IN ('r','p','v','m','S','f') AND c.relowner <> 'worf_migrator'::regrole
               AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                               AND d.objid = c.oid AND d.deptype = 'e')) THEN
    RAISE EXCEPTION 'maradt nem átadott objektum a public sémában';
  END IF;
END $$;

GRANT USAGE ON SCHEMA public TO worf_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO worf_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO worf_app;
REVOKE INSERT, UPDATE, DELETE ON public.alembic_version FROM worf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE worf_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO worf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE worf_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO worf_app;

-- egy beragadt írás megállítaná a pecsételést; a határt éles terhelésen kell beállítani
ALTER ROLE worf_app         SET transaction_timeout = '5min';
ALTER ROLE worf_app         SET idle_in_transaction_session_timeout = '60s';
ALTER ROLE worf_audit_admin SET transaction_timeout = '5min';

-- a migrátor sémát is létrehozhat; az auditjogú szerepek ne oldjanak fel nevet máshol, csak itt
ALTER ROLE worf_audit_reader SET search_path = pg_catalog, audit;
ALTER ROLE worf_audit_admin  SET search_path = pg_catalog, audit;
ALTER ROLE worf_sealer       SET search_path = pg_catalog, audit;
ALTER ROLE worf_verifier     SET search_path = pg_catalog, audit;
ALTER ROLE worf_maint        SET search_path = pg_catalog, audit;

COMMIT;

-- Superuser belépések nyoma a szervernaplóban (audit terv 3.). Tranzakción kívül, mert az ALTER SYSTEM így fut.
-- FIGYELEM: ezután az app NE fusson superuserként, különben minden módosítása a szervernaplóba kerül.
ALTER ROLE CURRENT_USER SET log_statement = 'mod';
ALTER SYSTEM SET log_connections = on;
SELECT pg_reload_conf();
