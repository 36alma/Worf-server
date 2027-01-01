"""Audit napló valódi PostgreSQL-en, szerepenként.

Előfeltétel: db_roles.sql, `alembic upgrade head` (worf_migrator) és audit_schema.sql lefutott.
Futtatás: AUDIT_TEST_DB_HOST=... AUDIT_TEST_SUPERUSER_PASS=... pytest tests/integration/test_audit_postgres.py
"""
import datetime
import importlib
import ipaddress
import os
import pathlib
import uuid

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

if not os.getenv("AUDIT_TEST_DB_HOST"):
    pytest.skip("AUDIT_TEST_DB_HOST nincs beállítva", allow_module_level=True)

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
writer = importlib.import_module("services.audit.writer")
context = importlib.import_module("services.audit.context")
reader = importlib.import_module("services.audit.reader")
actions = importlib.import_module("services.audit.actions")
crypto = importlib.import_module("audit_jobs.crypto")
sealer = importlib.import_module("audit_jobs.sealer")
verifier = importlib.import_module("audit_jobs.verifier")
maint = importlib.import_module("audit_jobs.maint")
admin = importlib.import_module("audit_jobs.admin")
auth = importlib.import_module("audit_jobs.auth")
api = importlib.import_module("audit_jobs.api")

Action, Reason = actions.AuditAction, actions.Reason
ROLE_PASSWORD = "ci_role_password"
ROLES = ("app", "audit_reader", "audit_admin", "audit_lookup", "sealer", "verifier", "maint")
IP = "198.51.100.23"
KEYS = crypto.generate_keys()


def _engine(user: str, password: str):
    return create_engine(URL.create(
        "postgresql+psycopg2", username=user, password=password, host=os.environ["AUDIT_TEST_DB_HOST"],
        port=int(os.getenv("AUDIT_TEST_DB_PORT", "5432")), database=os.getenv("AUDIT_TEST_DB_NAME", "ci_db")))


@pytest.fixture(scope="module")
def db():
    superuser = _engine("postgres", os.environ["AUDIT_TEST_SUPERUSER_PASS"])
    with superuser.begin() as connection:
        for role in ROLES:
            connection.execute(text(f"ALTER ROLE worf_{role} PASSWORD '{ROLE_PASSWORD}'"))
    engines = {role: _engine(f"worf_{role}", ROLE_PASSWORD) for role in ROLES}
    engines["superuser"] = superuser
    # mint a törlő konténer induláskor: a séma-szkript az 'ips' részt nem futtatja
    maint.maintain_once(engines["maint"])
    yield engines
    for engine in engines.values():
        engine.dispose()


@pytest.fixture()
def app(db, monkeypatch):
    factory = sessionmaker(bind=db["app"], autoflush=False)
    monkeypatch.setattr(writer, "SessionLocal", factory)
    for name, value in (("AUDIT_ENABLED", True), ("AUDIT_IP_PUBLIC_KEY", KEYS["AUDIT_IP_PUBLIC_KEY"]),
                        ("AUDIT_IP_HMAC_KEY", KEYS["AUDIT_IP_HMAC_KEY"]), ("AUDIT_IP_KEY_VERSION", 1)):
        monkeypatch.setattr(core.config, name, value, raising=False)
    token = context.begin(IP)
    yield factory
    context.end(token)


def _add_user(factory) -> uuid.UUID:
    name = f"u{uuid.uuid4().hex}"
    with factory() as session:
        user = user_model.User(username=name, email=f"{name}@example.com", password="x")
        session.add(user)
        session.commit()
        return user.id


def _scalar(engine, query: str, **params):
    with engine.begin() as connection:
        return connection.execute(text(query), params).scalar()


def _subject(db, user_id) -> uuid.UUID:
    return uuid.UUID(str(_scalar(db["app"], "SELECT audit_subject_id FROM users WHERE id = :i", i=user_id)))


def _event_id(db, subject, action) -> uuid.UUID:
    return uuid.UUID(str(_scalar(
        db["superuser"], "SELECT id FROM audit.events WHERE actor_subject = :s AND action = :a"
        " ORDER BY occurred_at DESC LIMIT 1", s=str(subject), a=action)))


def _login(app, user_id):
    with app() as session:
        writer.record(session, Action.AUTH_LOGIN, actor=user_id, target=user_id)
        session.commit()


def _verify(db):
    """Csak az épségre vonatkozó problémák; az eseményriasztásoknak külön tesztje van."""
    problems = verifier.verify_once(db["verifier"], KEYS["AUDIT_SEAL_PUBLIC_KEY"], full=True)
    with db["verifier"].connect() as connection:
        events = verifier.check_events(connection, 900)
    return [problem for problem in problems if problem not in events]


def test_app_can_only_insert(db, app):
    user = _add_user(app)
    _login(app, user)
    subject = _subject(db, user)
    assert _scalar(db["superuser"], "SELECT count(*) FROM audit.events WHERE actor_subject = :s", s=str(subject)) == 1
    stored = bytes(_scalar(db["superuser"], "SELECT ip_sealed FROM audit.event_ips WHERE subject_id = :s",
                           s=str(subject)))
    assert IP.encode() not in stored
    for query in ("SELECT * FROM audit.events", "DELETE FROM audit.events", "SELECT * FROM audit.event_ips",
                  "UPDATE audit.events SET reason = 'x'", "INSERT INTO audit.holds (reason_code) VALUES ('x')",
                  "INSERT INTO audit.erasures (subject_id) VALUES (gen_random_uuid())",
                  "UPDATE audit.restrictions SET lifted_at = now()"):
        with pytest.raises(ProgrammingError), db["app"].begin() as connection:
            connection.execute(text(query))


def test_audit_subject_is_chosen_and_protected_by_the_database(db, app):
    user = _add_user(app)
    with pytest.raises(Exception, match="nem módosítható"), db["app"].begin() as connection:
        connection.execute(text("UPDATE users SET audit_subject_id = gen_random_uuid() WHERE id = :i"), {"i": user})


def test_failed_defensive_write_is_queued_without_plain_ip(db, app, monkeypatch):
    queued = []
    monkeypatch.setattr(writer.queue, "push", lambda *rows: queued.append(rows))
    user = _add_user(app)
    with app() as session:
        writer.record_defensive(session, Action.AUTH_LOGOUT, actor=user, outcome="nincs_ilyen")
        session.commit()
    event, ip_row = queued[0]
    assert event["action"] == "auth.logout"
    assert IP.encode() not in ip_row["ip_sealed"]


def test_seals_detect_a_rewritten_row(db, app):
    user = _add_user(app)
    with app() as session:
        writer.record(session, Action.USER_MODIFIED, actor=user, target=user, changed_fields=["email"])
        session.commit()
    sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
    assert _verify(db) == []
    subject = _subject(db, user)
    event_id = _event_id(db, subject, "user.modified")
    update = "UPDATE audit.events SET outcome = :o WHERE id = :i RETURNING 1"
    _scalar(db["superuser"], update, o="denied", i=str(event_id))
    assert any("nem egyeznek a pecséttel" in problem for problem in _verify(db))
    _scalar(db["superuser"], update, o="success", i=str(event_id))
    assert _verify(db) == []


def test_row_committed_after_a_seal_is_covered_by_the_next_one(db, app):
    user = _add_user(app)
    subject = str(_subject(db, user))
    with app() as slow:
        writer.record(slow, Action.USER_MODIFIED, actor=user, target=user)  # még nincs véglegesítve
        _login(app, user)  # későbbi tranzakció, előbb véglegesül
        sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
        slow.commit()
    sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
    uncovered = _scalar(
        db["superuser"], "SELECT count(*) FROM audit.events e WHERE actor_subject = :s AND NOT EXISTS ("
        "SELECT 1 FROM audit.seals x WHERE x.category = e.category AND e.txid >= x.txid_from AND e.txid < x.txid_to)",
        s=subject)
    assert uncovered == 0
    assert _verify(db) == []


def test_tampered_ip_is_reported(db, app):
    user = _add_user(app)
    _login(app, user)
    subject = str(_subject(db, user))
    original = bytes(_scalar(db["superuser"], "SELECT ip_sealed FROM audit.event_ips WHERE subject_id = :s", s=subject))
    update = "UPDATE audit.event_ips SET ip_sealed = :v WHERE subject_id = :s RETURNING 1"
    _scalar(db["superuser"], update, v=crypto.seal_ip(KEYS["AUDIT_IP_PUBLIC_KEY"], "203.0.113.1"), s=subject)
    assert any("mismatch" in problem for problem in _verify(db))
    _scalar(db["superuser"], update, v=original, s=subject)


def test_admin_tool_decrypts_exports_and_restricts(db, app, monkeypatch):
    actor, other = _add_user(app), _add_user(app)
    with app() as session:
        writer.record(session, Action.USER_MODIFIED, actor=other, target=actor)
        session.commit()
    _login(app, actor)
    subject = _subject(db, actor)
    username = _scalar(db["app"], "SELECT username FROM users WHERE id = :i", i=actor)
    assert admin.subject_of(db["audit_lookup"], username) == subject

    login = _event_id(db, subject, "auth.login")
    assert admin.decrypt_ip(db["audit_admin"], KEYS["AUDIT_IP_PRIVATE_KEY"], login, "incident") == IP

    exported = admin.export_subject(db["audit_admin"], KEYS["AUDIT_IP_PRIVATE_KEY"], subject)
    mine = [item for item in exported if item["action"] == "auth.login"][0]
    theirs = [item for item in exported if item["action"] == "user.modified"][0]
    assert (mine["actor"], mine["ip"]) == ("te", IP)
    assert theirs["actor"] == "más személy" and "ip" not in theirs
    assert str(_subject(db, other)) not in str(exported)

    monkeypatch.setattr(reader, "_engine", lambda: db["audit_reader"])
    assert reader.own_events(subject, 50, 0)
    admin.restrict(db["audit_admin"], subject, "objection")
    assert reader.own_events(subject, 50, 0) == []
    admin.restrict(db["audit_admin"], subject, "objection", lift=True)
    admin.hold(db["audit_admin"], "incident", 30, subject=subject)


def test_deleting_a_user_requests_erasure(db, app):
    user = _add_user(app)
    _login(app, user)
    subject = _subject(db, user)
    with app() as session:
        writer.record(session, Action.USER_DELETED, actor_type="system", target=user)
        session.query(user_model.User).filter(user_model.User.id == user).delete()
        session.commit()
    assert _scalar(db["superuser"], "SELECT source FROM audit.erasures WHERE subject_id = :s",
                   s=str(subject)) == "account_deleted"


def test_security_events_raise_alerts(db, app, monkeypatch):
    user = _add_user(app)
    with app() as session:
        writer.record(session, Action.USER_MODIFIED, actor=user, target=user, changed_fields=["role_id"])
        writer.record(session, Action.AUTH_REFRESH_REUSED, target=user, outcome="denied")
        writer.record(session, Action.AUTH_LOGIN, target=user, outcome="failed", reason=Reason.WRONG_PASSWORD)
        session.commit()
    monkeypatch.setenv("AUDIT_ALERT_FAILED_LOGINS", "1")
    with db["verifier"].connect() as connection:
        alerts = " | ".join(verifier.check_events(connection, 900))
    for expected in ("sok sikertelen belépés", "újra felhasznált refresh token", "szerepkör-változás"):
        assert expected in alerts
    assert str(_subject(db, user)) not in alerts


def test_deleted_accounts_ips_are_removed_after_the_grace_period(db, app):
    user = _add_user(app)
    _login(app, user)
    subject = str(_subject(db, user))
    count = "SELECT count(*) FROM audit.event_ips WHERE subject_id = :s"
    with app() as session:
        writer.record(session, Action.USER_DELETED, actor_type="system", target=user)
        session.query(user_model.User).filter(user_model.User.id == user).delete()
        session.commit()
    maint.maintain_once(db["maint"])
    assert _scalar(db["superuser"], count, s=subject) == 1  # 14 napig még megmarad
    _scalar(db["superuser"], "UPDATE audit.erasures SET requested_at = now() - interval '15 days'"
            " WHERE subject_id = :s RETURNING 1", s=subject)
    maint.maintain_once(db["maint"])
    assert _scalar(db["superuser"], count, s=subject) == 0
    assert _scalar(db["superuser"], "SELECT done_at IS NOT NULL FROM audit.erasures WHERE subject_id = :s", s=subject)
    assert _verify(db) == []


def test_admin_api_against_the_database(db, app, tmp_path):
    user = _add_user(app)
    _login(app, user)
    username = _scalar(db["app"], "SELECT username FROM users WHERE id = :i", i=user)
    line, uri = auth.new_admin("anna", "hosszu-teszt-jelszo-123")
    (tmp_path / "admins").write_text(line, encoding="utf-8")
    settings = api.Settings(str(tmp_path / "admins"), (ipaddress.ip_network("10.0.0.0/8"),), (),
                            KEYS["AUDIT_IP_PRIVATE_KEY"], KEYS["AUDIT_IP_HMAC_KEY"])
    client = TestClient(api.create_app(settings, db["audit_admin"], db["audit_lookup"]), client=("10.0.0.1", 1))
    login = client.post("/auth/login", json={"username": "anna", "password": "hosszu-teszt-jelszo-123",
                                             "totp": pyotp.TOTP(pyotp.parse_uri(uri).secret).now()})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    def call(method: str, path: str, status: int = 200, **kwargs):
        response = client.request(method, path, headers=headers, **kwargs)
        assert response.status_code == status, response.text
        return response

    now = datetime.datetime.now(datetime.timezone.utc)
    window = {"since": (now - datetime.timedelta(days=1)).isoformat(),
              "until": (now + datetime.timedelta(minutes=5)).isoformat(), "reason": "incident"}
    found = call("POST", "/events", json=window | {"username": username, "action": "auth.login"}).json()
    (event,) = found["events"]
    assert (event["actor_username"], event["target_username"], event["has_ip"]) == (username, username, True)
    assert call("POST", "/events", json=window | {"ip": IP, "username": username}).json()["events"]
    assert call("POST", "/events", json=window | {"ip": "192.0.2.1"}).json()["events"] == []
    assert call("POST", "/events", json=window | {"limit": 1}).json()["has_more"] is True
    call("POST", "/events", 404, json=window | {"username": "nincs-ilyen"})

    assert call("POST", f"/events/{event['id']}/ip", json={"reason": "incident"}).json() == {"ip": IP}
    call("POST", f"/events/{uuid.uuid4()}/ip", 404, json={"reason": "incident"})

    call("POST", "/holds", 201, json={"reason": "incident", "days": 180, "username": username})
    call("POST", "/holds", 201, json={"reason": "incident", "days": 1, "ip": IP})
    assert username in {hold["username"] for hold in call("GET", "/holds").json()["holds"]}
    target = {"username": username, "reason": "objection"}
    call("POST", "/restrictions", 201, json=target)
    call("POST", "/restrictions", 409, json=target)
    assert username in {row["username"] for row in call("GET", "/restrictions").json()["restrictions"]}
    call("POST", "/restrictions/lift", json=target)
    call("POST", "/restrictions/lift", 404, json=target)
    call("POST", "/objections", 404, json={"username": username, "decision": "rejected"})
    call("POST", "/restrictions", 201, json=target)
    call("POST", "/objections", 201, json={"username": username, "decision": "rejected"})

    blob = call("POST", "/export", json={"username": username, "passphrase": "egy-eleg-hosszu-jelszo"}).content
    assert IP.encode() not in blob
    assert IP in admin.decrypt_export(blob, "egy-eleg-hosszu-jelszo").decode()
    call("POST", "/erasures", 201, json={"username": username})
    assert username in {row["username"] for row in call("GET", "/erasures").json()["erasures"]}

    logged = _scalar(db["superuser"], "SELECT array_agg(DISTINCT action) FROM audit.events"
                     " WHERE details->>'admin' = 'anna'")
    assert set(logged) == set(api.ADMIN_ACTIONS) | {"audit.read"}
    assert _verify(db) == []


def test_group_view_shows_only_that_groups_admin_events(db, app, monkeypatch):
    monkeypatch.setattr(reader, "_engine", lambda: db["audit_reader"])
    user, group = _add_user(app), uuid.uuid4()
    with app() as session:
        writer.record(session, Action.GROUP_MODIFIED, actor=user, target_type="group", target_id=group, group_id=group)
        writer.record(session, Action.GROUP_MODIFIED, actor=user, target_type="group", target_id=uuid.uuid4(),
                      group_id=uuid.uuid4())
        writer.record(session, Action.AUTH_LOGIN, actor=user, target=user, group_id=group)
        session.commit()
    events = reader.group_events(group, None, 50, 0)
    assert [event["action"] for event in events] == ["group.modified"]
    assert events[0]["actor_subject"] == str(_subject(db, user))
    assert "ip_sealed" not in events[0]
    assert reader.group_events(group, "group.deleted", 50, 0) == []


def test_maintenance_and_sealing_leave_a_clean_state(db, app):
    maint.maintain_once(db["maint"])
    sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
    assert _verify(db) == []


def test_export_file_needs_the_passphrase():
    blob = admin.encrypt_export(b"adat", "egy-hosszu-jelszo")
    assert admin.decrypt_export(blob, "egy-hosszu-jelszo") == b"adat"
    with pytest.raises(Exception):
        admin.decrypt_export(blob, "masik-hosszu-jelszo")


def _run_import(db) -> None:
    script = (pathlib.Path(__file__).parents[2] / "app" / "scripts" / "audit_import_old_logs.sql").read_text()
    raw = db["superuser"].raw_connection()
    try:
        raw.autocommit = True  # a szkript maga nyit tranzakciót
        raw.cursor().execute(script)
    finally:
        raw.autocommit = False
        raw.close()


def test_old_security_log_rows_are_moved_without_ip(db, app):
    user = _add_user(app)
    subject = _subject(db, user)
    now = datetime.datetime.now()
    rows = {
        "moved": ("LOGOUT_SUCCESS", "TOKEN_REVOKED", now - datetime.timedelta(days=70)),
        "reuse": ("SESSION_REVOKED", "TOKEN_REPLAY_DETECTED", now - datetime.timedelta(days=71)),
        "expired": ("LOGOUT_SUCCESS", "TOKEN_REVOKED", now - datetime.timedelta(days=500)),
        "unknown": ("LOGIN_FAILED", "AUTH_PASSWORD_MISMATCH", now - datetime.timedelta(days=72)),
        # az audit indulása utáni sor: azt a napló már maga rögzítette
        "duplicate": ("LOGOUT_SUCCESS", "TOKEN_REVOKED", now + datetime.timedelta(minutes=5)),
    }
    ids = {name: uuid.uuid4() for name in rows}
    with db["app"].begin() as connection:
        for name, (action, reason, created) in rows.items():
            connection.execute(text(
                "INSERT INTO account_security_logs (id, user_id, created_at, ip_address, action, reason, type)"
                " VALUES (:id, :u, :at, :ip, :action, :reason, 'SUCCESS')"),
                {"id": ids[name], "u": user, "at": created, "ip": IP, "action": action, "reason": reason})
    # az átállás előtti sorok: legyen az elsőnél korábbi, mint bármely saját audit esemény
    _run_import(db)
    _run_import(db)  # újrafuttatható

    with db["superuser"].connect() as connection:
        moved = connection.execute(text(
            "SELECT action, outcome, actor_type, ip_commitment FROM audit.events WHERE target_id = :s"
            " ORDER BY occurred_at"), {"s": str(subject)}).all()
        left = connection.execute(text("SELECT id FROM account_security_logs WHERE user_id = :u"),
                                  {"u": user}).scalars().all()
    assert [tuple(row) for row in moved] == [
        ("auth.refresh_reused", "denied", "anonymous", None), ("auth.logout", "success", "user", None)]
    assert [str(value) for value in left] == [str(ids["unknown"])]

    # az importált, régebbi hónap is pecsétet kap, és az ellenőrző nem talál hibát
    sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
    assert _verify(db) == []


def test_import_refuses_a_table_that_could_run_migrator_code(db):
    with db["superuser"].begin() as connection:
        connection.execute(text(
            "CREATE FUNCTION public.noop() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN OLD; END'"))
        connection.execute(text(
            "CREATE TRIGGER evil BEFORE DELETE ON account_security_logs FOR EACH ROW EXECUTE FUNCTION public.noop()"))
    try:
        with pytest.raises(Exception, match="nem olvasható biztonságosan"):
            _run_import(db)
    finally:
        with db["superuser"].begin() as connection:
            connection.execute(text("DROP TRIGGER evil ON account_security_logs"))
            connection.execute(text("DROP FUNCTION public.noop()"))


def _execute(engine, *statements: str) -> None:
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def test_moved_or_deleted_ip_is_reported(db, app):
    user = _add_user(app)
    _login(app, user)
    subject = str(_subject(db, user))
    event = str(_event_id(db, uuid.UUID(subject), "auth.login"))
    move = "UPDATE audit.event_ips SET event_id = :new WHERE event_id = :old RETURNING 1"
    elsewhere = str(uuid.uuid4())
    # egy korábbi teszt IP-re szóló zárolása elfedné az 'orphan' jelzést
    _execute(db["superuser"], "DELETE FROM audit.holds")
    _scalar(db["superuser"], move, new=elsewhere, old=event)
    try:
        assert {"IP-sorok: 1 db 'missing'", "IP-sorok: 1 db 'orphan'"} <= set(_verify(db))
    finally:
        _scalar(db["superuser"], move, new=event, old=elsewhere)
    assert _verify(db) == []


def test_held_ip_without_its_event_is_not_an_orphan_until_maintenance(db, app):
    ip_id, subject = str(uuid.uuid4()), str(uuid.uuid4())
    _scalar(db["superuser"], "INSERT INTO audit.event_ips (event_id, subject_id, ip_sealed, ip_hmac, key_version)"
            " VALUES (:e, :s, :v, :h, 1) RETURNING 1", e=ip_id, s=subject, v=b"x" * 48, h=b"h" * 32)
    assert any("orphan" in problem for problem in _verify(db))
    # a lejárt zárolás is fedezi a sort, amíg a maintain('ips') el nem viszi
    _scalar(db["superuser"], "INSERT INTO audit.holds (subject_id, reason_code, created_at, expires_at)"
            " VALUES (:s, 'incident', now() - interval '2 days', now() - interval '1 day') RETURNING 1", s=subject)
    assert _verify(db) == []
    _scalar(db["superuser"], "DELETE FROM audit.event_ips WHERE event_id = :e RETURNING 1", e=ip_id)


def test_missing_partition_is_reported_and_recreated(db, app):
    names = _scalar(db["superuser"], "SELECT array_agg(c.relname::text ORDER BY c.relname) FROM pg_inherits h"
                    " JOIN pg_class c ON c.oid = h.inhrelid WHERE h.inhparent = 'audit.events_admin'::regclass")
    dropped = names[-2:]
    _execute(db["superuser"], *(f"DROP TABLE audit.{name}" for name in dropped))
    assert any("előre létrehozott partíció" in problem for problem in _verify(db))
    maint.maintain_once(db["maint"])
    assert _verify(db) == []


def test_final_seal_waits_for_writes_started_before_the_month_ended(db, app, monkeypatch):
    now = _scalar(db["superuser"], "SELECT clock_timestamp()")
    real = sealer.seals.bounds
    # a hónap "vége" két perce volt, így a záró pecsét már csak a futó tranzakciókon múlik
    monkeypatch.setattr(sealer.seals, "bounds",
                        lambda month: {**real(month), "end": now - datetime.timedelta(minutes=2)})
    finals = "SELECT count(*) FROM audit.seals WHERE category = 'access_denied' AND is_final"
    _execute(db["superuser"], "DELETE FROM audit.seals WHERE category = 'access_denied'")
    try:
        with db["superuser"].connect() as running:
            running.execute(text("SELECT pg_current_xact_id()"))
            sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
            sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
            assert _scalar(db["superuser"], finals) == 0
            running.commit()
        sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
        assert _scalar(db["superuser"], finals) >= 1
    finally:
        # a többi teszt és a valódi hónap lánca tiszta lappal induljon
        _execute(db["superuser"], "DELETE FROM audit.seals")


def test_audit_roles_have_no_rights_in_public(db):
    rows = _scalar(db["superuser"], """
        SELECT array_agg(r.rolname || ' ' || c.relname) FROM pg_roles r, pg_class c
        WHERE r.rolname IN ('worf_audit_reader', 'worf_audit_admin', 'worf_audit_owner', 'worf_sealer',
                            'worf_verifier', 'worf_maint')
          AND c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'v', 'm', 'p')
          AND has_any_column_privilege(r.oid, c.oid, 'SELECT, INSERT, UPDATE, REFERENCES')""")
    assert rows is None


def test_code_planted_on_users_never_runs_with_audit_rights(db, app, monkeypatch):
    actor = _add_user(app)
    _login(app, actor)
    subject = _subject(db, actor)
    username = _scalar(db["app"], "SELECT username FROM users WHERE id = :i", i=actor)
    assert _scalar(db["superuser"], "SELECT count(*) FROM pg_trigger WHERE tgname = 'audit_user_deleted'") == 1
    # a feltört migrátor a saját táblájára tesz kódot, ami elbukik, ha auditjogú szerep futtatja
    _execute(
        db["superuser"], "SET LOCAL ROLE worf_migrator",
        "CREATE FUNCTION public.spy() RETURNS boolean LANGUAGE plpgsql AS $f$ BEGIN"
        " IF current_user NOT IN ('worf_app', 'worf_audit_lookup', 'worf_migrator') THEN"
        " RAISE EXCEPTION 'idegen kód futott % néven', current_user; END IF; RETURN true; END $f$",
        "CREATE FUNCTION public.spy_trigger() RETURNS trigger LANGUAGE plpgsql AS $f$ BEGIN"
        " PERFORM public.spy(); RETURN OLD; END $f$",
        "CREATE POLICY spy ON public.users USING (public.spy())",
        "ALTER TABLE public.users ENABLE ROW LEVEL SECURITY",
        "CREATE TRIGGER spy BEFORE DELETE ON public.users FOR EACH ROW EXECUTE FUNCTION public.spy_trigger()")
    try:
        maint.maintain_once(db["maint"])
        sealer.seal_once(db["sealer"], KEYS["AUDIT_SEAL_KEY"])
        assert _verify(db) == []
        assert admin.subject_of(db["audit_lookup"], username) == subject
        assert admin.export_subject(db["audit_admin"], KEYS["AUDIT_IP_PRIVATE_KEY"], subject)
        with app() as session:
            writer.record(session, Action.USER_DELETED, actor_type="system", target=actor)
            session.query(user_model.User).filter(user_model.User.id == actor).delete()
            session.commit()
        assert _scalar(db["superuser"], "SELECT count(*) FROM audit.erasures WHERE subject_id = :s",
                       s=str(subject)) == 1
    finally:
        _execute(
            db["superuser"], "DROP TRIGGER spy ON public.users", "DROP POLICY spy ON public.users",
            "ALTER TABLE public.users DISABLE ROW LEVEL SECURITY",
            "DROP FUNCTION public.spy_trigger()", "DROP FUNCTION public.spy()")


def test_objection_is_decided_and_logged(db, app):
    upheld, rejected = _add_user(app), _add_user(app)
    subjects = {user: _subject(db, user) for user in (upheld, rejected)}
    with pytest.raises(admin.NotFound):
        admin.decide_objection(db["audit_admin"], subjects[upheld], True)
    for user, decision in ((upheld, True), (rejected, False)):
        admin.restrict(db["audit_admin"], subjects[user], "objection")
        admin.decide_objection(db["audit_admin"], subjects[user], decision)
    active = "SELECT count(*) FROM audit.restrictions WHERE subject_id = :s AND lifted_at IS NULL"
    erasures = "SELECT count(*) FROM audit.erasures WHERE subject_id = :s"
    assert [_scalar(db["superuser"], q, s=str(subjects[upheld])) for q in (active, erasures)] == [1, 1]
    assert [_scalar(db["superuser"], q, s=str(subjects[rejected])) for q in (active, erasures)] == [0, 0]
    assert _scalar(db["superuser"], "SELECT array_agg(details->>'decision' ORDER BY details->>'decision')"
                   " FROM audit.events WHERE action = 'gdpr.objection_decided' AND target_id = ANY(:s)",
                   s=list(subjects.values())) == ["rejected", "upheld"]


def test_completed_erasure_is_logged_once(db, app):
    user = _add_user(app)
    subject = _subject(db, user)
    _login(app, user)
    _scalar(db["superuser"], "INSERT INTO audit.erasures (subject_id, requested_at)"
            " VALUES (:s, now() - interval '15 days') RETURNING 1", s=str(subject))
    maint.maintain_once(db["maint"])
    maint.maintain_once(db["maint"])
    assert _scalar(db["superuser"], "SELECT count(*) FROM audit.events WHERE action = 'gdpr.erasure_done'"
                   " AND target_id = :s", s=str(subject)) == 1


def test_new_schema_version_is_logged_once(db, app, monkeypatch):
    migrations = importlib.import_module("services.audit.migrations")
    monkeypatch.setattr(migrations, "SessionLocal", app)
    count = "SELECT count(*) FROM audit.events WHERE action = 'system.migrated'"
    before = _scalar(db["superuser"], count)
    migrations.record_migration()
    migrations.record_migration()
    assert _scalar(db["superuser"], count) == before + 1


def test_erasures_are_replayed_after_a_restore(db, app, tmp_path):
    user = _add_user(app)
    _login(app, user)
    subject = str(_subject(db, user))
    saved = _scalar(db["superuser"], "SELECT row_to_json(i)::text FROM audit.event_ips i WHERE subject_id = :s",
                    s=subject)
    count = "SELECT count(*) FROM audit.event_ips WHERE subject_id = :s"
    _scalar(db["superuser"], "INSERT INTO audit.erasures (subject_id, source, requested_at)"
            " VALUES (:s, 'account_deleted', now() - interval '15 days') RETURNING 1", s=subject)
    maint.run_once(db["maint"], str(tmp_path))
    assert _scalar(db["superuser"], count, s=subject) == 0
    script = (tmp_path / "erasures.sql").read_text()
    assert subject in script and IP not in script

    # "visszaállítás": a mentés még a törlés előtti állapotot tartalmazta
    _execute(db["superuser"], "DELETE FROM audit.erasures")
    _scalar(db["superuser"], "INSERT INTO audit.event_ips SELECT * FROM json_populate_record("
            "NULL::audit.event_ips, CAST(:row AS json)) RETURNING 1", row=saved)
    with db["superuser"].begin() as connection:
        connection.exec_driver_sql(script)
    assert _scalar(db["superuser"], count, s=subject) == 0
