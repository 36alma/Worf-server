-- A régi public.account_security_logs sorok átvitele az audit naplóba (IP nélkül). Egyszer, superuserként:
--   docker compose exec -T worf_db psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$DB_NAME" -f - < app/scripts/audit_import_old_logs.sql
-- Mikor: az audit_schema.sql és az app AUDIT_ENABLED=True indítása UTÁN, lehetőleg még ugyanabban a hónapban.
-- Az átvett hónapokat a pecsételő 15 percen belül lezárja; addig az ellenőrző jelezhet pecsételetlen sort.
-- Újra lefuttatható. A végén kiírja, melyik sorral mi lett:
--   import       átkerült                       expired    lejárt (1 évnél régebbi), törölve
--   duplicate    az audit már maga rögzítette   no_user    törölt fiók sora, törölve
--   already      korábban átkerült, törölve     unknown    ismeretlen művelet, a régi táblában MARAD
--   sealed_month a hónap már le van zárva, a régi táblában MARAD (1 év után a napi takarítás törli)
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '10s';

LOCK TABLE public.account_security_logs IN EXCLUSIVE MODE;
LOCK TABLE public.users IN ACCESS SHARE MODE;

-- A két tábla a migrátoré, ez a szkript viszont superuserként olvassa: ne futhasson le közben migrátor-kód.
DO $$
DECLARE t oid := 'public.account_security_logs'::regclass; u oid := 'public.users'::regclass;
BEGIN
  IF EXISTS (SELECT 1 FROM pg_class c WHERE c.oid IN (t, u) AND c.relkind <> 'r')
     OR EXISTS (SELECT 1 FROM pg_rewrite r WHERE r.ev_class IN (t, u))
     OR EXISTS (SELECT 1 FROM pg_trigger g WHERE g.tgrelid = t AND NOT g.tgisinternal) THEN
    RAISE EXCEPTION 'a régi napló vagy a users tábla nézet, szabály vagy trigger miatt nem olvasható biztonságosan';
  END IF;
  IF (SELECT count(*) FROM pg_attribute a WHERE NOT a.attisdropped AND (
        (a.attrelid = t AND a.attname IN ('id', 'user_id') AND a.atttypid = 'pg_catalog.uuid'::regtype)
        OR (a.attrelid = t AND a.attname = 'created_at' AND a.atttypid = 'pg_catalog.timestamp'::regtype)
        OR (a.attrelid = u AND a.attname IN ('id', 'audit_subject_id') AND a.atttypid = 'pg_catalog.uuid'::regtype)
        OR (a.attrelid = t AND a.attname IN ('action', 'reason')
            AND EXISTS (SELECT 1 FROM pg_type y WHERE y.oid = a.atttypid AND y.typtype = 'e')
            AND NOT EXISTS (SELECT 1 FROM pg_cast c WHERE c.castsource = a.atttypid)))) <> 7 THEN
    RAISE EXCEPTION 'a régi napló vagy a users tábla oszloptípusai nem a vártak';
  END IF;
END $$;

CREATE TEMP TABLE old_rows ON COMMIT DROP AS
  SELECT r.id, r.created_at AT TIME ZONE current_setting('TimeZone') AS at, u.audit_subject_id AS subject,
         r.action::text AS action, r.reason::text AS reason, NULL::text AS new_action, NULL::text AS fate
  FROM ONLY public.account_security_logs r LEFT JOIN ONLY public.users u ON u.id = r.user_id;

UPDATE pg_temp.old_rows SET new_action = CASE
  WHEN action = 'LOGOUT_SUCCESS' THEN 'auth.logout'
  WHEN action = 'SESSION_REVOKED' AND reason = 'TOKEN_REPLAY_DETECTED' THEN 'auth.refresh_reused'
  WHEN action = 'SESSION_REVOKED' THEN 'auth.session_revoked' END;

-- Az átállás (az első saját audit esemény) utáni régi sorok már benne vannak a naplóban.
-- A lejárat ugyanaz, mint az audit.maintain() partíciótörlésénél: a hónap elejétől 1 év mínusz 2 nap.
UPDATE pg_temp.old_rows o SET fate = CASE
  WHEN date_trunc('month', o.at AT TIME ZONE 'UTC') + interval '363 days' <= now() AT TIME ZONE 'UTC' THEN 'expired'
  WHEN EXISTS (SELECT 1 FROM audit.events e WHERE e.id = o.id) THEN 'already'
  WHEN o.at >= (SELECT coalesce(min(e.occurred_at), 'infinity') FROM audit.events e
                WHERE e.details IS DISTINCT FROM '{"method": "import"}'::jsonb) THEN 'duplicate'
  WHEN o.subject IS NULL THEN 'no_user'
  WHEN o.new_action IS NULL THEN 'unknown'
  WHEN EXISTS (SELECT 1 FROM audit.seals s WHERE s.category = 'security' AND s.is_final
               AND s.month = date_trunc('month', o.at AT TIME ZONE 'UTC')::date) THEN 'sealed_month'
  ELSE 'import' END;

-- A régebbi hónapoknak még nincs partíciója; a törlő (audit.maintain) ezeket is a szokásos időben dobja el.
DO $$
DECLARE m date; part text;
BEGIN
  FOR m IN SELECT DISTINCT date_trunc('month', at AT TIME ZONE 'UTC')::date FROM pg_temp.old_rows WHERE fate = 'import' LOOP
    part := format('events_security_%s', to_char(m, 'YYYYMM'));
    IF to_regclass(format('audit.%I', part)) IS NULL THEN
      EXECUTE format('CREATE TABLE audit.%I PARTITION OF audit.events_security FOR VALUES FROM (%L) TO (%L)',
        part, m::text || ' 00:00:00+00', ((m + interval '1 month')::date)::text || ' 00:00:00+00');
      EXECUTE format('ALTER TABLE audit.%I OWNER TO worf_audit_owner', part);
    END IF;
  END LOOP;
END $$;

-- Ki vonta vissza a munkamenetet, az a régi sorból nem derül ki; a token-újrahasználat névtelen kérés volt.
INSERT INTO audit.events (id, occurred_at, category, action, outcome, actor_type, actor_subject,
                          target_type, target_id, details)
  SELECT id, at, 'security', new_action,
         CASE new_action WHEN 'auth.refresh_reused' THEN 'denied' ELSE 'success' END,
         CASE new_action WHEN 'auth.logout' THEN 'user' WHEN 'auth.refresh_reused' THEN 'anonymous' ELSE 'system' END,
         CASE new_action WHEN 'auth.logout' THEN subject END,
         'user', subject, '{"method": "import"}'::jsonb
  FROM pg_temp.old_rows WHERE fate = 'import';

DELETE FROM ONLY public.account_security_logs
  WHERE id IN (SELECT id FROM pg_temp.old_rows WHERE fate IN ('import', 'already', 'expired', 'duplicate', 'no_user'));

SELECT fate, count(*) FROM pg_temp.old_rows GROUP BY fate ORDER BY fate;
COMMIT;
