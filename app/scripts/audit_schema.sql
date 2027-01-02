-- Nem az Alembic, hanem ez a kézzel, superuserként futtatott szkript hozza létre az audit sémát.
-- Sorrend: db_roles.sql -> migráció -> ez a szkript -> app indítása (AUDIT_ENABLED=True).
--   docker compose exec -T worf_db psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$DB_NAME" -f - < app/scripts/audit_schema.sql
-- Éles adat csak a jogi feltételek teljesülése után kerülhet bele.
-- Előfeltétel: lefutott a migráció, ami a users.audit_subject_id mezőt hozzáadja.
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
CREATE SCHEMA audit AUTHORIZATION worf_audit_owner;

-- Auditjogú szerep NEM kap semmit a public sémában: a tábla a migrátoré, aki RLS policyval, triggerrel vagy
-- nézettel a lekérdező jogával futtathatna kódot. A user kikeresésére külön szerep van, auditjog nélkül.
GRANT USAGE ON SCHEMA public TO worf_audit_lookup;
GRANT SELECT (id, audit_subject_id, username) ON public.users TO worf_audit_lookup;

SET LOCAL ROLE worf_audit_owner;

CREATE TABLE audit.events (
  id              uuid        NOT NULL,
  occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
  txid            xid8        NOT NULL DEFAULT pg_current_xact_id(),   -- a pecsételés határa
  category        text        NOT NULL CHECK (category IN ('security','admin','access_denied')),
  action          text        NOT NULL,
  outcome         text        NOT NULL CHECK (outcome IN ('success','denied','failed')),
  actor_type      text        NOT NULL CHECK (actor_type IN ('user','system','cli','anonymous')),
  actor_subject   uuid,       -- users.audit_subject_id, NEM users.id
  client_id       text,
  target_type     text,
  target_id       uuid,       -- ha a cél user: szintén audit_subject_id
  group_id        uuid,
  request_id      uuid,
  changed_fields  text[],
  reason          text,
  details         jsonb,
  count           integer     NOT NULL DEFAULT 1 CHECK (count > 0),
  ip_commitment   bytea       CHECK (octet_length(ip_commitment) = 32),   -- audit.ip_commitment()
  reported_at     timestamptz,           -- késve beírt esemény eredeti ideje az app szerint
  PRIMARY KEY (category, occurred_at, id)
) PARTITION BY LIST (category);

CREATE INDEX ON audit.events (txid);
CREATE INDEX ON audit.events (id);
CREATE INDEX ON audit.events (actor_subject, occurred_at);
CREATE INDEX ON audit.events (target_id, occurred_at);
CREATE INDEX ON audit.events (group_id, occurred_at);

CREATE TABLE audit.events_security      PARTITION OF audit.events FOR VALUES IN ('security')      PARTITION BY RANGE (occurred_at);
CREATE TABLE audit.events_admin         PARTITION OF audit.events FOR VALUES IN ('admin')         PARTITION BY RANGE (occurred_at);
CREATE TABLE audit.events_access_denied PARTITION OF audit.events FOR VALUES IN ('access_denied') PARTITION BY RANGE (occurred_at);

CREATE TABLE audit.event_ips (
  event_id      uuid        PRIMARY KEY,
  subject_id    uuid,       -- a szereplő, akié az IP; névtelen kérésnél NULL
  ip_sealed     bytea       NOT NULL CHECK (octet_length(ip_sealed) > 32),   -- sealed box, minden sorban új véletlen kulccsal
  ip_hmac       bytea       NOT NULL CHECK (octet_length(ip_hmac) = 32),     -- IPv4: /32, IPv6: /64
  key_version   smallint    NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON audit.event_ips (created_at);
CREATE INDEX ON audit.event_ips (subject_id);
CREATE INDEX ON audit.event_ips (ip_hmac);

-- A lenyomat a titkosított IP-re készül, ezért az ellenőrzéshez nem kell visszafejteni.
-- Az app ugyanezt a képletet számolja Pythonban.
CREATE FUNCTION audit.ip_commitment(event_id uuid, subject_id uuid, key_version smallint, ip_hmac bytea, ip_sealed bytea)
RETURNS bytea LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog, pg_temp AS $f$
  SELECT sha256(uuid_send(event_id)
             || coalesce(uuid_send(subject_id), '\x00000000000000000000000000000000'::bytea)
             || int2send(key_version) || ip_hmac || ip_sealed)
$f$;

CREATE TABLE audit.erasures (            -- visszaállított mentésre ebből kell a törléseket megismételni
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_id   uuid NOT NULL,
  source       text NOT NULL DEFAULT 'approved' CHECK (source IN ('account_deleted','approved')),
  requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  done_at      timestamptz
);
-- fióktörlésből egy sor userenként; jóváhagyott kérelem többször is felvehető
CREATE UNIQUE INDEX erasures_account_deleted ON audit.erasures (subject_id) WHERE source = 'account_deleted';
CREATE INDEX ON audit.erasures (subject_id);

CREATE TABLE audit.holds (               -- jogi igény / incidens miatti zárolás
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_id   uuid,                     -- pontosan az egyik: user,
  event_id     uuid,                     --   egyetlen esemény,
  ip_hmac      bytea,                    --   vagy egy IP minden eseménye (névtelen támadónál is)
  reason_code  text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  expires_at   timestamptz NOT NULL CHECK (expires_at <= created_at + interval '180 days'),
  CHECK (num_nonnulls(subject_id, event_id, ip_hmac) = 1)
);

CREATE TABLE audit.restrictions (        -- korlátozás (18. és 21. cikk)
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_id   uuid NOT NULL,
  reason_code  text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  lifted_at    timestamptz
);
CREATE UNIQUE INDEX restrictions_active ON audit.restrictions (subject_id) WHERE lifted_at IS NULL;

CREATE TABLE audit.seals (               -- kategóriánként és havonta egy lánc
  category     text     NOT NULL,
  month        date     NOT NULL,
  generation   smallint NOT NULL,        -- dumpból visszaállítás után nő, mert a txid-számláló újraindul
  seq          integer  NOT NULL,
  txid_from    xid8     NOT NULL,        -- >=
  txid_to      xid8     NOT NULL,        -- <   (pg_snapshot_xmin a pecsételéskor)
  seal_txid    xid8     NOT NULL DEFAULT pg_current_xact_id(),   -- csak a DB adja; a záró pecsét feltétele
  row_count    bigint   NOT NULL,        -- 0 is pecsétet kap
  digest       bytea    NOT NULL,
  prev_digest  bytea    NOT NULL,
  is_final     boolean  NOT NULL DEFAULT false,
  signature    bytea    NOT NULL,        -- Ed25519
  key_version  smallint NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (category, month, generation, seq)
);

CREATE TABLE audit.maintenance_runs (
  part         text        NOT NULL,
  finished_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  ips_deleted  bigint      NOT NULL,
  created      integer     NOT NULL,
  dropped      integer     NOT NULL,
  skipped      integer     NOT NULL,     -- lock_timeout miatt elhalasztva
  PRIMARY KEY (part, finished_at)
);

CREATE FUNCTION audit.is_held(p_subject uuid, p_event uuid, p_hmac bytea) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
  SELECT EXISTS (SELECT 1 FROM audit.holds h WHERE h.expires_at > now()
    AND (h.subject_id = p_subject OR h.event_id = p_event OR h.ip_hmac = p_hmac))
$f$;

-- Az app nem vehet fel törlési kérelmet: a fiók tényleges törlésekor ez a trigger írja be.
CREATE FUNCTION audit.on_user_deleted() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
BEGIN
  -- a tábla a migrátoré: saját típusra cserélve az oszlopot a hozzá írt típuskonverzió itt futna le
  IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = TG_RELID AND attname = 'audit_subject_id'
                 AND atttypid = 'pg_catalog.uuid'::regtype AND NOT attisdropped) THEN
    RAISE EXCEPTION 'a users.audit_subject_id típusa megváltozott';
  END IF;
  INSERT INTO audit.erasures (subject_id, source) VALUES (OLD.audit_subject_id, 'account_deleted')
  ON CONFLICT (subject_id) WHERE source = 'account_deleted'
  DO UPDATE SET requested_at = clock_timestamp(), done_at = NULL;
  RETURN NULL;
END $f$;

-- Részenként, külön tranzakcióban kell hívni: 'ips', 'security', 'admin', 'access_denied'.
-- A partíció létrehozása és eldobása kizárólagos zárat kér, ami a naplózott műveleteket (a belépést is) feltartja.
CREATE FUNCTION audit.maintain(p_part text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, pg_temp SET lock_timeout = '2s' AS $f$
DECLARE
  r record; m date; part_name text; n bigint := 0; k bigint;
  c_created int := 0; c_dropped int := 0; c_skipped int := 0;
  this_month date := date_trunc('month', now() AT TIME ZONE 'UTC')::date;
  keep interval;
BEGIN
  IF p_part = 'ips' THEN
    DELETE FROM audit.event_ips e
      -- a vállalt 90 napból 1 nap a napi futásé, 1 nap a helyi sorból késve beírt eseményé
      WHERE e.created_at < now() - interval '88 days'
        AND NOT audit.is_held(e.subject_id, e.event_id, e.ip_hmac);
    GET DIAGNOSTICS n = ROW_COUNT;

    -- zárolás miatt megmaradt IP, amelynek az eseménye (access_denied) közben lejárt
    DELETE FROM audit.event_ips e
      WHERE date_trunc('month', e.created_at AT TIME ZONE 'UTC') + interval '88 days' <= now() AT TIME ZONE 'UTC'
        AND NOT EXISTS (SELECT 1 FROM audit.events v WHERE v.id = e.event_id)
        AND NOT audit.is_held(e.subject_id, e.event_id, e.ip_hmac);
    GET DIAGNOSTICS k = ROW_COUNT;
    n := n + k;

    DELETE FROM audit.event_ips e USING audit.erasures x
      WHERE x.subject_id = e.subject_id AND x.requested_at < now() - interval '14 days'
        -- 'account_deleted' sort csak a törlési trigger írhat; a public.users táblát itt szándékosan nem kérdezzük le
        AND (x.source = 'account_deleted' OR e.created_at <= x.requested_at + interval '24 hours')   -- a helyi sor legfeljebb 24 órát késhet
        AND NOT audit.is_held(e.subject_id, e.event_id, e.ip_hmac);
    GET DIAGNOSTICS k = ROW_COUNT;
    n := n + k;

    WITH finished AS (
      UPDATE audit.erasures x SET done_at = now()
        WHERE x.done_at IS NULL AND x.requested_at < now() - interval '14 days'
          AND NOT EXISTS (SELECT 1 FROM audit.event_ips e WHERE e.subject_id = x.subject_id
                          AND (x.source = 'account_deleted' OR e.created_at <= x.requested_at + interval '24 hours'))
        RETURNING x.subject_id)
    INSERT INTO audit.events (id, category, action, outcome, actor_type, target_type, target_id)
      SELECT gen_random_uuid(), 'admin', 'gdpr.erasure_done', 'success', 'system', 'user', f.subject_id
        FROM finished f;
    -- a mentések (35 nap) és az IP-ellenőrzés (90 nap) is hivatkozik rá
    DELETE FROM audit.erasures WHERE done_at < now() - interval '90 days';
    DELETE FROM audit.holds WHERE expires_at < now();

  ELSIF p_part IN ('security','admin','access_denied') THEN
    -- 2 nappal a vállalt határ (90 nap, 1 év) előtt, lásd az 'ips' résznél
    keep := CASE p_part WHEN 'access_denied' THEN interval '90 days' ELSE interval '1 year' END - interval '2 days';

    -- 3 hónapra előre: hiányzó partíciónál minden naplózott művelet leállna
    FOR i IN 0..3 LOOP
      m := (this_month + make_interval(months => i))::date;
      part_name := format('events_%s_%s', p_part, to_char(m, 'YYYYMM'));
      CONTINUE WHEN to_regclass(format('audit.%I', part_name)) IS NOT NULL;
      BEGIN
        EXECUTE format('CREATE TABLE audit.%I PARTITION OF audit.%I FOR VALUES FROM (%L) TO (%L)',
          part_name, 'events_' || p_part,
          m::text || ' 00:00:00+00', ((m + interval '1 month')::date)::text || ' 00:00:00+00');
        c_created := c_created + 1;
      EXCEPTION WHEN lock_not_available THEN c_skipped := c_skipped + 1;
      END;
    END LOOP;

    -- lejárat: a legrégebbi sor éri el a felső határt, így egy sor sem marad tovább
    FOR r IN
      SELECT c.relname FROM pg_inherits h JOIN pg_class c ON c.oid = h.inhrelid
      WHERE h.inhparent = format('audit.%I', 'events_' || p_part)::regclass
        AND to_date(right(c.relname, 6), 'YYYYMM') + keep <= now() AT TIME ZONE 'UTC'
    LOOP
      BEGIN
        EXECUTE format('DELETE FROM audit.event_ips e USING audit.%I p WHERE e.event_id = p.id
                        AND NOT audit.is_held(e.subject_id, e.event_id, e.ip_hmac)', r.relname);
        GET DIAGNOSTICS k = ROW_COUNT;
        EXECUTE format('DROP TABLE audit.%I', r.relname);
        n := n + k; c_dropped := c_dropped + 1;
      EXCEPTION WHEN lock_not_available THEN c_skipped := c_skipped + 1;
      END;
    END LOOP;
  ELSE
    RAISE EXCEPTION 'ismeretlen rész: %', p_part;
  END IF;

  INSERT INTO audit.maintenance_runs (part, ips_deleted, created, dropped, skipped)
    VALUES (p_part, n, c_created, c_dropped, c_skipped);
END $f$;

-- Átírt, indokolatlanul hiányzó vagy esemény nélküli IP-sorok. Üresnek kell lennie.
CREATE VIEW audit.ip_problems AS
  SELECT e.id AS event_id, 'mismatch' AS problem
    FROM audit.events e JOIN audit.event_ips i ON i.event_id = e.id
    WHERE e.ip_commitment IS DISTINCT FROM
          audit.ip_commitment(i.event_id, i.subject_id, i.key_version, i.ip_hmac, i.ip_sealed)
  UNION ALL
  SELECT e.id, 'missing'
    FROM audit.events e
    WHERE e.ip_commitment IS NOT NULL AND e.occurred_at > now() - interval '87 days'
      AND NOT EXISTS (SELECT 1 FROM audit.event_ips i WHERE i.event_id = e.id)
      -- a lejárt türelmi idejű törlési kérelem indokolja a hiányt, akkor is, ha zárolás miatt még nincs lezárva
      AND NOT EXISTS (SELECT 1 FROM audit.erasures x WHERE x.subject_id = e.actor_subject
                      AND x.requested_at < now() - interval '14 days'
                      AND (x.source = 'account_deleted' OR e.occurred_at <= x.requested_at + interval '24 hours'))
  UNION ALL
  SELECT i.event_id, 'orphan'
    FROM audit.event_ips i
    WHERE NOT EXISTS (SELECT 1 FROM audit.events e WHERE e.id = i.event_id)
      -- a lejárt zárolás is számít, amíg a következő maintain('ips') az IP-vel együtt nem törli
      AND NOT EXISTS (SELECT 1 FROM audit.holds h
                      WHERE h.subject_id = i.subject_id OR h.event_id = i.event_id OR h.ip_hmac = i.ip_hmac);

-- Az app olvasója csak ezt látja: a korlátozott érintettek sorai nélkül.
CREATE VIEW audit.visible_events WITH (security_barrier = true) AS
  SELECT e.id, e.occurred_at, e.reported_at, e.category, e.action, e.outcome, e.actor_type, e.actor_subject,
         e.client_id, e.target_type, e.target_id, e.group_id, e.request_id, e.changed_fields, e.reason, e.details, e.count
  FROM audit.events e
  WHERE NOT EXISTS (SELECT 1 FROM audit.restrictions x WHERE x.lifted_at IS NULL
                    AND (x.subject_id = e.actor_subject OR x.subject_id = e.target_id));

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA audit FROM PUBLIC;
GRANT USAGE ON SCHEMA audit TO worf_app, worf_audit_reader, worf_audit_admin, worf_sealer, worf_verifier, worf_maint;
GRANT EXECUTE ON FUNCTION audit.maintain(text) TO worf_maint;
GRANT SELECT ON audit.erasures TO worf_maint;                        -- a mentésen kívüli másolathoz
-- a nézet a hívó nevében futtatja a függvényeit
GRANT EXECUTE ON FUNCTION audit.ip_commitment(uuid, uuid, smallint, bytea, bytea) TO worf_verifier;

-- írás: az app és az audit-admin is. Nem adható meg: occurred_at, txid, event_ips.created_at
GRANT INSERT (id, category, action, outcome, actor_type, actor_subject, client_id, target_type, target_id,
              group_id, request_id, changed_fields, reason, details, count, ip_commitment, reported_at)
  ON audit.events TO worf_app, worf_audit_admin;
GRANT INSERT (event_id, subject_id, ip_sealed, ip_hmac, key_version) ON audit.event_ips TO worf_app, worf_audit_admin;

GRANT SELECT ON audit.visible_events TO worf_audit_reader;
GRANT SELECT ON audit.events TO worf_audit_admin, worf_sealer, worf_verifier;
GRANT SELECT ON audit.event_ips, audit.erasures, audit.holds, audit.restrictions, audit.maintenance_runs TO worf_audit_admin;
GRANT INSERT (subject_id, reason_code), UPDATE (lifted_at) ON audit.restrictions TO worf_audit_admin;
GRANT INSERT (subject_id) ON audit.erasures TO worf_audit_admin;      -- a source itt mindig 'approved'
GRANT INSERT (subject_id, event_id, ip_hmac, reason_code, expires_at) ON audit.holds TO worf_audit_admin;
GRANT SELECT ON audit.ip_problems, audit.maintenance_runs, audit.erasures TO worf_verifier;
GRANT SELECT ON audit.seals TO worf_sealer, worf_verifier, worf_audit_admin;
GRANT INSERT (category, month, generation, seq, txid_from, txid_to, row_count, digest, prev_digest,
              is_final, signature, key_version) ON audit.seals TO worf_sealer;

SELECT audit.maintain('security'), audit.maintain('admin'), audit.maintain('access_denied');

RESET ROLE;
CREATE TRIGGER audit_user_deleted AFTER DELETE ON public.users
  FOR EACH ROW EXECUTE FUNCTION audit.on_user_deleted();
COMMIT;
