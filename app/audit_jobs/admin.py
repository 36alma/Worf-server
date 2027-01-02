"""audit-admin parancssori eszköz (szerep: worf_audit_admin; userkeresés: worf_audit_lookup).

Itt van egyedül az IP-k privát kulcsa. Minden művelet maga is audit esemény.

    python -m audit_jobs.admin list --user NÉV --days 30
    python -m audit_jobs.admin decrypt-ip ESEMÉNY_ID --reason incident
    python -m audit_jobs.admin hold --user NÉV --days 90 --reason incident
    python -m audit_jobs.admin restrict NÉV --reason objection     (unrestrict NÉV)
    python -m audit_jobs.admin erase NÉV
    python -m audit_jobs.admin export NÉV --out /export/fajl.enc  (visszafejtés: decrypt-export)
    python -m audit_jobs.admin add-admin NÉV                     (a webes felület kezelője)
"""
import argparse
import datetime
import getpass
import json
import os
from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from audit_jobs import auth, common, crypto

REASONS = ("incident", "legal_claim", "access_request", "objection", "authority_request", "erasure_request")

_INSERT_EVENT = text(
    "INSERT INTO audit.events (id, category, action, outcome, actor_type, target_type, target_id, reason, details)"
    " VALUES (:id, :category, :action, :outcome, 'cli', :target_type, :target_id, :reason, CAST(:details AS jsonb))")


class NotFound(Exception):
    """Nincs ilyen felhasználó, IP vagy aktív bejegyzés. Az üzenet a kezelőnek szól."""


def _record(connection: Connection, action: str, reason: str | None = None, target_type: str | None = None,
            target_id: UUID | None = None, admin: str | None = None, category: str = "admin",
            outcome: str = "success", decision: str | None = None) -> None:
    """`admin` a webes felület bejelentkezett kezelője; a parancssorból futtatva nincs."""
    connection.execute(_INSERT_EVENT, {
        "id": str(uuid4()), "category": category, "action": action, "outcome": outcome, "reason": reason,
        "target_type": target_type, "target_id": str(target_id) if target_id else None,
        "details": json.dumps({key: value for key, value in (("admin", admin), ("decision", decision)) if value}
                              ) if admin or decision else None})


def record_login(db: Engine, admin: str | None, success: bool) -> None:
    """A webes felület belépései. Sikertelennél a név csak akkor kerül be, ha létező kezelőé."""
    with db.begin() as connection:
        _record(connection, "audit.login", admin=admin, category="security",
                outcome="success" if success else "failed")


def subject_of(lookup: Engine, username: str) -> UUID:
    with lookup.connect() as connection:
        value = connection.execute(text(
            "SELECT audit_subject_id FROM public.users WHERE username = :u"), {"u": username}).scalar()
    if value is None:
        raise NotFound("Nincs ilyen felhasználó.")
    return UUID(str(value))


@dataclass(frozen=True)
class EventFilter:
    """Az időablak kötelező; a többi szűkít. `subject`: szereplőként VAGY célpontként."""
    since: datetime.datetime
    until: datetime.datetime
    subject: UUID | None = None
    group_id: UUID | None = None
    category: str | None = None
    action: str | None = None
    outcome: str | None = None
    actor_type: str | None = None
    ip_hmac: bytes | None = None


_SEARCH = text(
    "SELECT e.id::text AS id, e.occurred_at, e.reported_at, e.category, e.action, e.outcome, e.actor_type,"
    " e.actor_subject::text AS actor_subject, e.client_id, e.target_type, e.target_id::text AS target_id,"
    " e.group_id::text AS group_id, e.request_id::text AS request_id, e.changed_fields, e.reason, e.details,"
    " e.count, i.event_id IS NOT NULL AS has_ip FROM audit.events e"
    " LEFT JOIN audit.event_ips i ON i.event_id = e.id"
    " WHERE e.occurred_at >= :since AND e.occurred_at < :until"
    " AND (CAST(:subject AS uuid) IS NULL OR e.actor_subject = CAST(:subject AS uuid)"
    "      OR e.target_id = CAST(:subject AS uuid))"
    " AND (CAST(:group_id AS uuid) IS NULL OR e.group_id = CAST(:group_id AS uuid))"
    " AND (CAST(:category AS text) IS NULL OR e.category = :category)"
    " AND (CAST(:action AS text) IS NULL OR e.action = :action)"
    " AND (CAST(:outcome AS text) IS NULL OR e.outcome = :outcome)"
    " AND (CAST(:actor_type AS text) IS NULL OR e.actor_type = :actor_type)"
    " AND (CAST(:ip_hmac AS bytea) IS NULL OR i.ip_hmac = :ip_hmac)"
    " ORDER BY e.occurred_at DESC, e.id DESC LIMIT :limit OFFSET :offset")


def search_events(db: Engine, filters: EventFilter, reason: str, limit: int, offset: int = 0,
                  admin: str | None = None) -> list[dict[str, Any]]:
    params: dict[str, Any] = asdict(filters) | {"limit": limit, "offset": offset}
    for key in ("subject", "group_id"):
        params[key] = str(params[key]) if params[key] else None
    with db.begin() as connection:
        rows = connection.execute(_SEARCH, params).mappings().all()
        _record(connection, "audit.read", reason, "user" if filters.subject else None, filters.subject, admin)
    return [dict(row) for row in rows]


def list_rows(db: Engine, query: str, admin: str | None = None) -> list[dict[str, Any]]:
    """Rögzített lekérdezés az audit táblákra; az olvasás maga is esemény."""
    with db.begin() as connection:
        rows = [dict(row) for row in connection.execute(text(query)).mappings()]
        _record(connection, "audit.read", admin=admin)
    return rows


def usernames(lookup: Engine, subjects: set[str]) -> dict[str, str]:
    """Audit azonosító -> felhasználónév. A törölt fiókoké hiányzik."""
    if not subjects:
        return {}
    with lookup.connect() as connection:
        rows = connection.execute(text(
            "SELECT audit_subject_id::text AS subject, username FROM public.users"
            " WHERE audit_subject_id = ANY(CAST(:s AS uuid[]))"), {"s": sorted(subjects)}).all()
    return {row[0]: row[1] for row in rows}


def decrypt_ip(db: Engine, private_key: str, event_id: UUID, reason: str, admin: str | None = None) -> str:
    with db.begin() as connection:
        sealed = connection.execute(text(
            "SELECT ip_sealed FROM audit.event_ips WHERE event_id = :e"), {"e": str(event_id)}).scalar()
        if sealed is None:
            raise NotFound("Ehhez az eseményhez nincs (már) IP.")
        _record(connection, "audit.ip_decrypted", reason, "event", event_id, admin)
    return crypto.open_ip(private_key, bytes(sealed))


def hold(db: Engine, reason: str, days: int, subject: UUID | None = None, event_id: UUID | None = None,
         hmac_value: bytes | None = None, admin: str | None = None) -> None:
    with db.begin() as connection:
        connection.execute(text(
            "INSERT INTO audit.holds (subject_id, event_id, ip_hmac, reason_code, expires_at)"
            " VALUES (:s, :e, :h, :r, now() + make_interval(days => :days))"),
            {"s": str(subject) if subject else None, "e": str(event_id) if event_id else None,
             "h": hmac_value, "r": reason, "days": days})
        _record(connection, "audit.hold_created", reason, "user" if subject else None, subject, admin)


def restrict(db: Engine, subject: UUID, reason: str, lift: bool = False, admin: str | None = None) -> None:
    with db.begin() as connection:
        if lift:
            lifted = connection.execute(text(
                "UPDATE audit.restrictions SET lifted_at = now() WHERE subject_id = :s AND lifted_at IS NULL"),
                {"s": str(subject)})
            if not lifted.rowcount:
                raise NotFound("Nincs érvényes korlátozás ennél a felhasználónál.")
        else:
            connection.execute(text(
                "INSERT INTO audit.restrictions (subject_id, reason_code) VALUES (:s, :r)"),
                {"s": str(subject), "r": reason})
        _record(connection, "gdpr.restriction_lifted" if lift else "gdpr.restricted", reason, "user", subject, admin)


def erase(db: Engine, subject: UUID, admin: str | None = None) -> None:
    with db.begin() as connection:
        connection.execute(text("INSERT INTO audit.erasures (subject_id) VALUES (:s)"), {"s": str(subject)})
        _record(connection, "gdpr.erasure_requested", "erasure_request", "user", subject, admin)


def decide_objection(db: Engine, subject: UUID, upheld: bool, admin: str | None = None) -> None:
    """Tiltakozás elbírálása (21. cikk). Beérkezéskor a korlátozás már érvényben van.

    `upheld`: nincs kényszerítő erejű indok a folytatásra, ezért a törlés rögzítésre kerül (a korlátozás marad).
    Különben a korlátozás feloldódik.
    """
    with db.begin() as connection:
        active = connection.execute(text(
            "SELECT 1 FROM audit.restrictions WHERE subject_id = :s AND lifted_at IS NULL"),
            {"s": str(subject)}).first()
        if active is None:
            raise NotFound("Nincs érvényes korlátozás: a tiltakozás beérkezésekor azt kell először rögzíteni.")
        if upheld:
            connection.execute(text("INSERT INTO audit.erasures (subject_id) VALUES (:s)"), {"s": str(subject)})
        else:
            connection.execute(text(
                "UPDATE audit.restrictions SET lifted_at = now() WHERE subject_id = :s AND lifted_at IS NULL"),
                {"s": str(subject)})
        _record(connection, "gdpr.objection_decided", "objection", "user", subject, admin,
                decision="upheld" if upheld else "rejected")


def export_subject(db: Engine, private_key: str, subject: UUID,
                   admin: str | None = None) -> list[dict[str, Any]]:
    """Az érintett hozzáférési kérelme: minden esemény, ahol szereplő vagy célpont, saját IP-vel.

    Más személy azonosítója nem kerül bele.
    """
    me = str(subject)
    with db.begin() as connection:
        rows = connection.execute(text(
            "SELECT e.occurred_at::text AS occurred_at, e.category, e.action, e.outcome, e.actor_type,"
            " e.actor_subject::text AS actor_subject, e.target_type, e.target_id::text AS target_id, e.reason,"
            " e.count, i.ip_sealed, i.subject_id::text AS ip_subject FROM audit.events e"
            " LEFT JOIN audit.event_ips i ON i.event_id = e.id"
            " WHERE e.actor_subject = :s OR e.target_id = :s ORDER BY e.occurred_at"), {"s": me}).mappings().all()
        _record(connection, "gdpr.exported", "access_request", "user", subject, admin)
    result: list[dict[str, Any]] = []
    for row in rows:
        item = {key: row[key] for key in (
            "occurred_at", "category", "action", "outcome", "target_type", "reason", "count")}
        if row["actor_subject"] == me:
            item["actor"] = "te"
        else:
            item["actor"] = {"system": "rendszer", "cli": "rendszergazda"}.get(row["actor_type"], "más személy")
        item["about_you"] = row["target_id"] == me
        if row["ip_sealed"] is not None and row["ip_subject"] == me:
            item["ip"] = crypto.open_ip(private_key, bytes(row["ip_sealed"]))
        result.append(item)
    return result


def _export_key(passphrase: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(passphrase.encode())


def encrypt_export(data: bytes, passphrase: str) -> bytes:
    salt, nonce = os.urandom(16), os.urandom(12)
    return salt + nonce + AESGCM(_export_key(passphrase, salt)).encrypt(nonce, data, None)


def decrypt_export(blob: bytes, passphrase: str) -> bytes:
    return AESGCM(_export_key(passphrase, blob[:16])).decrypt(blob[16:28], blob[28:], None)


def purge_old_exports(folder: str, days: int = 7) -> None:
    limit = datetime.datetime.now().timestamp() - days * 86400
    for entry in os.scandir(folder):
        if entry.is_file() and entry.name.endswith(".enc") and entry.stat().st_mtime < limit:
            os.remove(entry.path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audit-admin")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list")
    listing.add_argument("--user")
    listing.add_argument("--days", type=int, default=7)
    listing.add_argument("--limit", type=int, default=100)
    ip = commands.add_parser("decrypt-ip")
    ip.add_argument("event_id", type=UUID)
    ip.add_argument("--reason", required=True, choices=REASONS)
    holding = commands.add_parser("hold")
    target = holding.add_mutually_exclusive_group(required=True)
    target.add_argument("--user")
    target.add_argument("--event", type=UUID)
    target.add_argument("--ip")
    holding.add_argument("--days", type=int, required=True, choices=range(1, 181), metavar="1..180")
    holding.add_argument("--reason", required=True, choices=REASONS)
    for name in ("restrict", "unrestrict"):
        command = commands.add_parser(name)
        command.add_argument("user")
        command.add_argument("--reason", required=True, choices=REASONS)
    commands.add_parser("erase").add_argument("user")
    objection = commands.add_parser("objection")
    objection.add_argument("user")
    objection.add_argument("--decision", required=True, choices=("upheld", "rejected"))
    export = commands.add_parser("export")
    export.add_argument("user")
    export.add_argument("--out", required=True)
    commands.add_parser("add-admin").add_argument("name")
    decrypt = commands.add_parser("decrypt-export")
    decrypt.add_argument("path")
    return parser


def _run_export(db: Engine, lookup: Engine, username: str, out: str) -> None:
    passphrase = getpass.getpass("Az export jelszava: ")
    if len(passphrase) < 12:
        raise SystemExit("Legalább 12 karakteres jelszó kell.")
    data = export_subject(db, common.required("AUDIT_IP_PRIVATE_KEY"), subject_of(lookup, username))
    with open(out, "xb") as handle:
        os.chmod(out, 0o600)
        handle.write(encrypt_export(json.dumps(data, ensure_ascii=False, indent=1).encode(), passphrase))
    purge_old_exports(os.path.dirname(os.path.abspath(out)))
    print(f"{len(data)} esemény, titkosítva: {out}")


def _add_admin(name: str) -> None:
    password = getpass.getpass("Jelszó (legalább 14 karakter): ")
    if len(password) < 14 or password != getpass.getpass("Még egyszer: "):
        raise SystemExit("Rövid vagy nem egyező jelszó.")
    line, uri = auth.new_admin(name, password)
    print(f"Hitelesítő appba (csak most látszik):\n  {uri}\nEz a sor kerüljön az AUDIT_ADMINS_FILE fájlba:\n{line}")


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    if args.command == "add-admin":
        _add_admin(args.name)
        return
    if args.command == "decrypt-export":
        with open(args.path, "rb") as handle:
            print(decrypt_export(handle.read(), getpass.getpass("Az export jelszava: ")).decode())
        return
    try:
        _dispatch(args, common.engine(), common.engine("LOOKUP_DB_USER", "LOOKUP_DB_PASS"))
    except NotFound as exc:
        raise SystemExit(str(exc)) from None


def _dispatch(args: argparse.Namespace, db: Engine, lookup: Engine) -> None:
    if args.command == "list":
        subject = subject_of(lookup, args.user) if args.user else None
        now = datetime.datetime.now(datetime.timezone.utc)
        window = EventFilter(now - datetime.timedelta(days=args.days), now + datetime.timedelta(minutes=1), subject)
        for row in search_events(db, window, "access_request" if subject else "incident", args.limit):
            print(json.dumps(row, default=str, ensure_ascii=False))
    elif args.command == "decrypt-ip":
        print(decrypt_ip(db, common.required("AUDIT_IP_PRIVATE_KEY"), args.event_id, args.reason))
    elif args.command == "hold":
        hold(db, args.reason, args.days,
             subject=subject_of(lookup, args.user) if args.user else None, event_id=args.event,
             hmac_value=crypto.ip_hmac(common.required("AUDIT_IP_HMAC_KEY"), args.ip) if args.ip else None)
    elif args.command == "objection":
        decide_objection(db, subject_of(lookup, args.user), args.decision == "upheld")
    elif args.command in ("restrict", "unrestrict"):
        restrict(db, subject_of(lookup, args.user), args.reason, lift=args.command == "unrestrict")
    elif args.command == "erase":
        erase(db, subject_of(lookup, args.user))
    else:
        _run_export(db, lookup, args.user, args.out)


if __name__ == "__main__":
    main()
