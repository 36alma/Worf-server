"""Audit események írása.

    audit.record(db, AuditAction.GROUP_MEMBER_REMOVED, target=user, group_id=group_id)   # a művelet tranzakciójában
    audit.record_defensive(db, AuditAction.AUTH_LOGOUT, target=user)                     # védekező művelet
    audit.record_failure(AuditAction.AUTH_LOGIN, target=user, reason=Reason.WRONG_PASSWORD)  # saját sessionben
    audit.record_done(AuditAction.USER_MODIFIED, target=user_id)                         # már véglegesített művelet

`AUDIT_ENABLED=False` esetén mindegyik hatástalan.
"""
import threading
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any, cast
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from uuid6 import uuid7

from audit_jobs import crypto
from core import config, errorhandel, logger
from db.session import SessionLocal
from models import user_model
from services.audit import context, queue, tables
from services.audit.actions import ALLOWED_DETAILS, AuditAction, Reason

# Az ismétlődő megtagadások összevonási ablaka (mp).
COALESCE_SECONDS = 60.0


@dataclass(frozen=True)
class Entry:
    """Egy még be nem írt esemény. A `user` azonosítók itt már audit azonosítók."""
    action: AuditAction
    outcome: str
    actor_type: str
    actor_subject: UUID | None
    client_id: str | None
    target_type: str | None
    target_id: UUID | None
    group_id: UUID | None
    request_id: UUID | None
    changed_fields: tuple[str, ...] | None
    reason: str | None
    details: tuple[tuple[str, Any], ...] | None
    ip: str | None
    count: int = 1


def subject_of(db: Session, user: "user_model.User | UUID | None") -> UUID | None:
    """`users.audit_subject_id`. Mindig a DB-ből: az értéket trigger adja, az ORM objektumé elavult lehet."""
    if user is None:
        return None
    user_id = user if isinstance(user, UUID) else user.id
    return cast("UUID | None", db.query(user_model.User.audit_subject_id).filter(
        user_model.User.id == user_id).scalar())


def _entry(db: Session, action: AuditAction, *, outcome: str, target: "user_model.User | UUID | None",
           target_type: str | None, target_id: UUID | None, group_id: UUID | None,
           reason: Reason | None, changed_fields: Iterable[str] | None, details: dict[str, Any] | None,
           actor: "user_model.User | UUID | None", actor_type: str | None,
           client_id: str | None = None, with_ip: bool = True, anonymous: bool = False) -> Entry:
    current = context.current()
    actor_ref = actor if actor is not None else (current.actor_id if current else None)
    actor_subject = None if anonymous else subject_of(db, actor_ref)
    if actor_type is None:
        actor_type = current.actor_type if current else None
    if actor_type is None:
        actor_type = "user" if actor_subject else ("anonymous" if current else "system")
    if target is not None:
        target_type, target_id = "user", subject_of(db, target)
    unknown = set(details or {}) - ALLOWED_DETAILS
    if unknown:
        raise ValueError(f"Nem engedélyezett audit details kulcs: {sorted(unknown)}")
    return Entry(
        action=action, outcome=outcome, actor_type=actor_type, actor_subject=actor_subject,
        client_id=client_id or (current.client_id if current and not anonymous else None), target_type=target_type, target_id=target_id,
        group_id=group_id, request_id=current.request_id if current else None,
        changed_fields=tuple(sorted(changed_fields)) if changed_fields else None,
        reason=reason.value if reason else None,
        details=tuple(details.items()) if details else None,
        # A nyilvános link látogatójáról IP sem kerül a naplóba.
        ip=current.ip if current and with_ip and not anonymous
        and action is not AuditAction.SHARE_LINK_ACCESSED else None)


def build_rows(entry: Entry) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(events sor, event_ips sor). Az IP itt titkosítódik, nyílt alakban nem megy tovább."""
    event_id = uuid7()
    event: dict[str, Any] = {
        "id": event_id, "category": entry.action.category.value, "action": entry.action.code,
        "outcome": entry.outcome, "actor_type": entry.actor_type, "actor_subject": entry.actor_subject,
        "client_id": entry.client_id, "target_type": entry.target_type, "target_id": entry.target_id,
        "group_id": entry.group_id, "request_id": entry.request_id,
        "changed_fields": list(entry.changed_fields) if entry.changed_fields else None,
        "reason": entry.reason, "details": dict(entry.details) if entry.details else None,
        "count": entry.count, "ip_commitment": None}
    if not entry.ip:
        return event, None
    try:
        hmac_value = crypto.ip_hmac(config.AUDIT_IP_HMAC_KEY, entry.ip)
    except ValueError:
        return event, None
    sealed = crypto.seal_ip(config.AUDIT_IP_PUBLIC_KEY, entry.ip)
    ip_row: dict[str, Any] = {
        "event_id": event_id, "subject_id": entry.actor_subject, "ip_sealed": sealed, "ip_hmac": hmac_value,
        "key_version": config.AUDIT_IP_KEY_VERSION}
    event["ip_commitment"] = crypto.ip_commitment(
        event_id, entry.actor_subject, config.AUDIT_IP_KEY_VERSION, hmac_value, sealed)
    return event, ip_row


def write_rows(db: Session, event: dict[str, Any], ip_row: dict[str, Any] | None) -> None:
    db.execute(tables.events.insert().values(**event))
    if ip_row is not None:
        db.execute(tables.event_ips.insert().values(**ip_row))


def record(db: Session, action: AuditAction, *, target: "user_model.User | UUID | None" = None,
           target_type: str | None = None, target_id: UUID | None = None, group_id: UUID | None = None,
           outcome: str = "success", reason: Reason | None = None,
           changed_fields: Iterable[str] | None = None, details: dict[str, Any] | None = None,
           actor: "user_model.User | UUID | None" = None, actor_type: str | None = None,
           client_id: str | None = None, with_ip: bool = True) -> None:
    """A hívó tranzakciójában ír; ha az audit nem menthető, a művelet sem megy végbe."""
    if not config.AUDIT_ENABLED:
        return
    entry = _entry(db, action, outcome=outcome, target=target, target_type=target_type, target_id=target_id,
                   group_id=group_id, reason=reason, changed_fields=changed_fields, details=details,
                   actor=actor, actor_type=actor_type, client_id=client_id, with_ip=with_ip)
    write_rows(db, *build_rows(entry))


def record_defensive(db: Session, action: AuditAction, **fields: Any) -> None:
    """Védekező művelethez (kijelentkezés, visszavonás, zárolás, jelszócsere): audit hiba nem állítja meg."""
    if not config.AUDIT_ENABLED:
        return
    db.flush()  # a művelet saját hibája itt bukjon ki, ne az audit hibájaként nyelődjön el
    rows = None
    try:
        with db.begin_nested():
            rows = build_rows(_entry(db, action, **_defaults(fields)))
            write_rows(db, *rows)
    except SQLAlchemyError as exc:
        _failed(action, exc, rows)


def record_now(action: AuditAction, **fields: Any) -> None:
    """Saját tranzakcióban ír; ha nem sikerül, a hívó művelet is hibára fut (pl. belépés token kiadása előtt)."""
    if not config.AUDIT_ENABLED:
        return
    with SessionLocal() as db:
        write_rows(db, *build_rows(_entry(db, action, **_defaults(fields))))
        db.commit()


def record_done(action: AuditAction, **fields: Any) -> None:
    """A művelet már véglegesítve van (saját tranzakcióban futó segédosztály): külön ír, hiba esetén sorba tesz."""
    if not config.AUDIT_ENABLED:
        return
    rows = None
    try:
        with SessionLocal() as db:
            rows = build_rows(_entry(db, action, **_defaults(fields)))
            write_rows(db, *rows)
            db.commit()
    except SQLAlchemyError as exc:
        _failed(action, exc, rows)


def _defaults(fields: dict[str, Any]) -> dict[str, Any]:
    base: dict[str, Any] = dict.fromkeys(
        ("target", "target_type", "target_id", "group_id", "reason", "changed_fields", "details",
         "actor", "actor_type", "client_id"))
    base["outcome"] = "success"
    base["with_ip"], base["anonymous"] = True, False
    base.update(fields)
    return base


def _failed(action: AuditAction, exc: Exception,
            rows: tuple[dict[str, Any], dict[str, Any] | None] | None) -> None:
    logger.error(False, {"event": "AuditWriteFailed", "action": action.code, "error_type": type(exc).__name__},
                 "Az audit esemény nem írható.")
    if rows is not None:
        queue.push(*rows)


# Az IP nélküli, nagy forgalmú események óránként összesítve.
_WINDOWS = {AuditAction.SHARE_LINK_ACCESSED: 3600.0}


class _Coalescer:
    """Az első esemény azonnal beíródik; az ablakon belüli ismétlések egy `count` sorban követik."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._repeats: dict[tuple[Any, ...], int] = {}

    def admit(self, entry: Entry) -> bool:
        key = (entry.action, entry.actor_subject, entry.target_id, entry.reason, entry.ip, entry.details)
        with self._lock:
            if key in self._repeats:
                self._repeats[key] += 1
                return False
            self._repeats[key] = 0
        timer = threading.Timer(_WINDOWS.get(entry.action, COALESCE_SECONDS), self._flush, args=(key, entry))
        timer.daemon = True
        timer.start()
        return True

    def _flush(self, key: tuple[Any, ...], entry: Entry) -> None:
        with self._lock:
            repeats = self._repeats.pop(key, 0)
        if repeats:
            _write_own(replace(entry, count=repeats))


_coalescer = _Coalescer()


def _write_own(entry: Entry) -> None:
    rows = None
    try:
        with SessionLocal() as db:
            rows = build_rows(entry)
            write_rows(db, *rows)
            db.commit()
    except SQLAlchemyError as exc:
        _failed(entry.action, exc, rows)


def record_failure(action: AuditAction, *, outcome: str = "failed", **fields: Any) -> None:
    """Megtagadott vagy hibás művelet: saját sessionben, hogy a rollback ne vigye el. Sosem dob kivételt.

    Az azonos események egy időablakon belül egy sorba vonódnak össze.
    """
    if not config.AUDIT_ENABLED:
        return
    try:
        with SessionLocal() as db:
            entry = _entry(db, action, **_defaults({**fields, "outcome": outcome}))
        if _coalescer.admit(entry):
            _write_own(entry)
    except Exception as exc:  # noqa: BLE001 - a naplózás hibája nem változtathatja meg a választ
        _failed(action, exc, None)


def _vote_path() -> bool:
    current = context.current()
    return bool(current and current.path.startswith("/v1/vote"))


def _on_denial(kind: str, permission: str | None) -> None:
    # A szavazásnál csak számláló készül: se szereplő, se IP (a szavazás titkossága miatt).
    record_failure(AuditAction.ACCESS_DENIED, outcome="denied", reason=Reason(kind),
                   details={"permission": permission} if permission else None, anonymous=_vote_path())


def record_rate_limited() -> None:
    record_failure(AuditAction.ACCESS_RATE_LIMITED, outcome="denied", reason=Reason.RATE_LIMIT,
                   anonymous=_vote_path())


errorhandel.set_denial_hook(_on_denial)
