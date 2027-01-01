"""Ellenőrző és riasztó (szerep: worf_verifier).

15 percenként a riasztási feltételeket nézi, naponta a teljes pecsétláncot és az IP-sorokat is.
A pecsétekről nincs külső másolat: aki superuserként a naplót és a pecséteket is átírja és a kulcsot is
ismeri, azt ez nem veszi észre.
"""
import datetime
import os
import time

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from audit_jobs import common, crypto, seals

_ZERO = bytes(32)
_PARTS = ("ips", *common.CATEGORIES)


def _partitions(connection: Connection, category: str) -> set[str]:
    return set(connection.execute(text(
        "SELECT c.relname FROM pg_inherits h JOIN pg_class c ON c.oid = h.inhrelid"
        " WHERE h.inhparent = CAST(:parent AS regclass)"), {"parent": f"audit.events_{category}"}).scalars())


def check_chains(connection: Connection, public_key: str) -> list[str]:
    problems: list[str] = []
    now = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
    for category in common.CATEGORIES:
        partitions = _partitions(connection, category)
        months = connection.execute(text(
            "SELECT DISTINCT month FROM audit.seals WHERE category = :c ORDER BY month"), {"c": category}).scalars().all()
        for month in months:
            problems += _check_month(connection, category, month, partitions, public_key, now)
    return problems


def _check_month(connection: Connection, category: str, month: datetime.date, partitions: set[str],
                 public_key: str, now: datetime.datetime) -> list[str]:
    name = f"{category} {month:%Y-%m}"
    rows = connection.execute(text(
        "SELECT generation, seq, txid_from::text AS txid_from, txid_to::text AS txid_to, row_count, digest,"
        " prev_digest, is_final, signature, key_version FROM audit.seals"
        " WHERE category = :c AND month = :m ORDER BY generation, seq"), {"c": category, "m": month}).all()
    latest = rows[-1].generation
    present = common.partition_name(category, month) in partitions
    expires = seals.bounds(month)["start"] + datetime.timedelta(days=common.KEEP[category])
    if not present and now < expires:
        return [f"{name}: a hónap partíciója idő előtt eltűnt"]
    problems: list[str] = []
    expected_seq, previous, txid_to = 1, _ZERO, 0
    generation = rows[0].generation
    for row in rows:
        if row.generation != generation:
            generation, expected_seq, previous, txid_to = row.generation, 1, bytes(row.prev_digest), 0
        txid_from, upper = int(row.txid_from), int(row.txid_to)
        if row.seq != expected_seq or bytes(row.prev_digest) != previous or txid_from != txid_to:
            problems.append(f"{name}: megszakadt a pecsétlánc (generáció {row.generation}, {row.seq}. pecsét)")
        if not crypto.verify(public_key, bytes(row.signature), seals.message(
                category, month, row.generation, row.seq, txid_from, upper, row.row_count, bytes(row.digest),
                bytes(row.prev_digest), row.is_final, row.key_version)):
            problems.append(f"{name}: hibás aláírás (generáció {row.generation}, {row.seq}. pecsét)")
        # Visszaállítás előtti generáció tartalma a txid-k ütközése miatt nem számolható újra.
        if present and row.generation == latest:
            content, count = seals.digest(connection, category, month, txid_from, upper, bytes(row.prev_digest))
            if content != bytes(row.digest) or count != row.row_count:
                problems.append(f"{name}: a sorok nem egyeznek a pecséttel ({row.seq}. pecsét)")
        expected_seq, previous, txid_to = row.seq + 1, bytes(row.digest), upper
    if present and rows[-1].is_final and seals.digest(
            connection, category, month, txid_to, 2 ** 63, _ZERO)[1]:
        problems.append(f"{name}: a záró pecsét után új sor jelent meg")
    return problems


def check_ips(connection: Connection) -> list[str]:
    rows = connection.execute(text("SELECT problem, count(*) AS n FROM audit.ip_problems GROUP BY problem")).all()
    return [f"IP-sorok: {row.n} db '{row.problem}'" for row in rows]


def check_health(connection: Connection) -> list[str]:
    problems: list[str] = []
    stale = connection.execute(text(
        "SELECT count(*) FROM audit.events e WHERE e.occurred_at < now() - interval '45 minutes'"
        " AND NOT EXISTS (SELECT 1 FROM audit.seals s WHERE s.category = e.category"
        "   AND s.month = date_trunc('month', e.occurred_at AT TIME ZONE 'UTC')::date AND e.txid < s.txid_to)")).scalar_one()
    if stale:
        problems.append(f"{stale} db 45 percnél régebbi pecsételetlen sor")
    for part in _PARTS:
        runs = connection.execute(text(
            "SELECT finished_at > now() - interval '48 hours' AS fresh, skipped FROM audit.maintenance_runs"
            " WHERE part = :p ORDER BY finished_at DESC LIMIT 2"), {"p": part}).all()
        if not runs or not runs[0].fresh:
            problems.append(f"maintain('{part}') 48 órája nem futott le")
        if len(runs) == 2 and all(run.skipped for run in runs):
            problems.append(f"maintain('{part}'): két egymást követő elhalasztott partícióművelet")
    now = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
    month = common.month_start(now)
    for category in common.CATEGORIES:
        existing, upcoming = _partitions(connection, category), month
        ahead = 0
        for _ in range(3):
            upcoming = common.next_month(upcoming)
            ahead += common.partition_name(category, upcoming) in existing
        if ahead < 2:
            problems.append(f"{category}: kevesebb mint 2 előre létrehozott partíció")
    orphaned = connection.execute(text(
        "SELECT count(*) FROM audit.erasures x WHERE x.source = 'account_deleted'"
        " AND x.requested_at BETWEEN now() - interval '7 days' AND now() - interval '15 minutes'"
        " AND NOT EXISTS (SELECT 1 FROM audit.events e WHERE e.action = 'user.deleted'"
        "   AND e.target_id = x.subject_id)")).scalar_one()
    if orphaned:
        problems.append(f"{orphaned} db fióktörlés 'user.deleted' esemény nélkül")
    return problems


# (leírás, feltétel, ennyitől riaszt) - az ellenőrzés időablakán belüli eseményekre
_EVENT_RULES = (
    ("sok sikertelen belépés", "action IN ('auth.login', 'auth.mfa', 'audit.login') AND outcome = 'failed'", "AUDIT_ALERT_FAILED_LOGINS"),
    ("újra felhasznált refresh token", "action = 'auth.refresh_reused'", None),
    ("audit export", "action IN ('gdpr.exported', 'audit.exported')", None),
    ("adatexport-kérés érkezett", "action = 'gdpr.export_requested'", None),
    ("szerepkör-változás felhasználón", "action = 'user.modified' AND 'role_id' = ANY(changed_fields)", None),
)


def check_events(connection: Connection, window: int) -> list[str]:
    """A biztonsági eseményekre vonatkozó riasztások. Csak darabszám megy ki, személyes adat nem."""
    problems: list[str] = []
    for label, condition, limit_var in _EVENT_RULES:
        limit = int(os.environ.get(limit_var, "20")) if limit_var else 1
        count = connection.execute(text(
            f"SELECT coalesce(sum(count), 0) FROM audit.events WHERE {condition}"  # nosec B608 - rögzített feltételek
            " AND occurred_at > now() - make_interval(secs => :window)"), {"window": window}).scalar_one()
        if count >= limit:
            problems.append(f"{label}: {count} db az elmúlt {window // 60} percben")
    silent = connection.execute(text(
        "SELECT EXISTS (SELECT 1 FROM audit.events WHERE occurred_at < now() - interval '24 hours')"
        " AND NOT EXISTS (SELECT 1 FROM audit.events WHERE category = 'security'"
        "   AND occurred_at > now() - interval '24 hours')")).scalar_one()
    if silent:
        problems.append("gyanús csend: 24 órája nincs biztonsági esemény")
    return problems


def verify_once(db: Engine, public_key: str, full: bool, window: int = 900) -> list[str]:
    with db.connect() as connection, connection.begin():
        problems = check_health(connection) + check_events(connection, window)
        if full:
            problems += check_chains(connection, public_key) + check_ips(connection)
    return problems


def main() -> None:
    db = common.engine()
    key = common.required("AUDIT_SEAL_PUBLIC_KEY")
    interval = int(os.environ.get("AUDIT_VERIFY_INTERVAL", "900"))
    last_full = [0.0]

    def job() -> None:
        full = interval <= 0 or time.monotonic() - last_full[0] >= 86400 or not last_full[0]
        problems = verify_once(db, key, full, interval or 900)
        if full:
            last_full[0] = time.monotonic()
        common.alert(problems)
        common.log.info("ellenőrzés kész (teljes=%s), %d probléma", full, len(problems))
        if interval <= 0 and problems:
            raise SystemExit(1)

    common.run_forever(job, interval)


if __name__ == "__main__":
    main()
