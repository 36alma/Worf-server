"""Admin műveletek: fiók kézi zárolása és feloldása, IP tiltása. Mindegyik friss 2FA-kódot kér."""
import datetime
import ipaddress
from typing import Any
from uuid import UUID

import pyotp
import redis
from sqlalchemy import or_

from core import PermissionDeniedError, RecordNotFoundError, UserNotFoundError, ValidationError, config, logger
from db.session import SessionLocal
from models import user_model
from models.security import banned_ip_model, locked_users_model
from models.user.user_model import Totp_Type
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.auth.MFA.utils.limits import check_mfa_attempt
from services.auth.MFA.utils.totp_cover import TOTP_Cover
from services.auth.token.session_revocation import revoke_user_sessions
from services.permissions.coverage import require_coverage
from services.security import ip_ban, protection
from services.user.utils.get.user_id_corver import UserID

MAX_BAN_DAYS = 90


def _now() -> datetime.datetime:
    return datetime.datetime.now(config.Timezone_OBJ)


def _deny(ip: str, message: str, actor_id: UUID) -> None:
    raise PermissionDeniedError(ip=ip, message=message, client_message=message, extra={"actor_id": str(actor_id)})


def require_fresh_totp(ip: str, actor_id: UUID, code: str) -> None:
    """A kérést küldő admin hitelesítő appjának aktuális kódja; egy kód egyszer használható."""
    check_mfa_attempt(ip, actor_id)
    with SessionLocal() as db:
        actor = db.query(user_model.User).filter(user_model.User.id == actor_id).first()
        if actor is None or not actor.is_2fa_enable or actor.totp_type != Totp_Type.TOTP or actor.totp_secret is None:
            _deny(ip, "Ehhez a művelethez hitelesítő appos kétlépcsős azonosítás kell.", actor_id)
        assert actor is not None and actor.totp_secret is not None
        secret = actor.totp_secret
    if not pyotp.TOTP(TOTP_Cover().decode(secret)).verify(code):
        _deny(ip, "Hibás hitelesítő kód.", actor_id)
    mark_totp_used(ip, actor_id, code)


def mark_totp_used(ip: str, actor_id: UUID, code: str) -> None:
    """Egy már ellenőrzött TOTP kód felhasználttá jelölése; másodszorra elutasítja."""
    try:
        if not protection.client().set(f"login:totp-used:{actor_id}:{code}", "1", ex=120, nx=True):
            _deny(ip, "Ezt a kódot már felhasználtad, várd meg a következőt.", actor_id)
    except redis.RedisError as exc:
        logger.warning(ip, {"error_type": type(exc).__name__}, "A 2FA-kód ismétlése nem ellenőrizhető.")


def _target(ip: str, actor_id: UUID, user_id: UUID) -> str:
    """A célfiók e-mailje; saját magát és magasabb jogosultságút nem lehet zárolni vagy feloldani."""
    if actor_id == user_id:
        _deny(ip, "A saját fiókodat nem zárolhatod és nem oldhatod fel.", actor_id)
    with SessionLocal() as db:
        row = db.query(user_model.User.email).filter(user_model.User.id == user_id).first()
    if row is None:
        raise UserNotFoundError(ip=ip, message="A felhasználó nem található.", extra={})
    require_coverage(ip, actor_id, user_id=user_id)
    return str(row[0])


def lock_account(ip: str, actor_id: UUID, user_id: UUID, reason: str, hours: int | None, code: str) -> None:
    require_fresh_totp(ip, actor_id, code)
    _target(ip, actor_id, user_id)
    Locked = locked_users_model.LockedUsers
    with SessionLocal() as db:
        db.query(Locked).filter(Locked.user_id == user_id, Locked.lifted_at.is_(None)).update(
            {Locked.lifted_at: _now()}, synchronize_session=False)
        db.add(Locked(user_id=user_id, reason=reason, locked_by=actor_id,
                      expires_at=_now() + datetime.timedelta(hours=hours) if hours else None))
        audit.record(db, AuditAction.ACCOUNT_LOCKED, actor=actor_id, target=user_id, details={"method": "admin"})
        db.commit()
    revoke_user_sessions(ip, user_id)
    from services.user.admin_guard import notify_user  # késői import: az admin_guard a user szolgáltatást tölti be
    notify_user(ip, user_id, "Egy rendszergazda zárolta a fiókodat.")


def unlock_account(ip: str, actor_id: UUID, user_id: UUID, code: str) -> None:
    """A kézi és az automatikus zárolást is feloldja."""
    require_fresh_totp(ip, actor_id, code)
    email = _target(ip, actor_id, user_id)
    Locked = locked_users_model.LockedUsers
    with SessionLocal() as db:
        db.query(Locked).filter(Locked.user_id == user_id, Locked.lifted_at.is_(None)).update(
            {Locked.lifted_at: _now()}, synchronize_session=False)
        audit.record(db, AuditAction.ACCOUNT_UNLOCKED, actor=actor_id, target=user_id)
        db.commit()
    protection.reset(email)


def list_locks(limit: int, offset: int) -> list[dict[str, Any]]:
    """Az érvényes kézi zárolások; az automatikusak lejárnak maguktól, azok az audit naplóban látszanak."""
    Locked, User = locked_users_model.LockedUsers, user_model.User
    with SessionLocal() as db:
        rows = db.query(Locked, User.username).join(User, User.id == Locked.user_id).filter(
            Locked.lifted_at.is_(None), or_(Locked.expires_at.is_(None), Locked.expires_at > _now())
        ).order_by(Locked.created_at.desc()).limit(limit).offset(offset).all()
        return [{"user_id": UserID().encode(lock.user_id), "username": username, "reason": lock.reason,
                 "created_at": lock.created_at, "expires_at": lock.expires_at} for lock, username in rows]


def _require_enabled(ip: str) -> None:
    if not protection.enabled():
        raise ValidationError("Az IP-tiltás nincs bekapcsolva (BAN_HMAC_KEY).", extra={}, ip=ip)


def ban_ip(ip: str, actor_id: UUID, address: str, reason: str, days: int, code: str) -> UUID:
    _require_enabled(ip)
    require_fresh_totp(ip, actor_id, code)
    try:
        if ipaddress.ip_address(address) == ipaddress.ip_address(ip):
            _deny(ip, "A saját IP-címedet nem tilthatod le.", actor_id)
        return ip_ban.ban(address, reason, _now() + datetime.timedelta(days=days), ip_ban.SCOPE_ALL, actor_id)
    except ValueError as exc:
        raise ValidationError(str(exc), extra={}, ip=ip) from exc


def unban_ip(ip: str, actor_id: UUID, ban_id: UUID | None, address: str | None, code: str) -> int:
    """Egy tiltás azonosító alapján, vagy egy cím összes érvényes tiltása."""
    _require_enabled(ip)
    require_fresh_totp(ip, actor_id, code)
    Banned = banned_ip_model.BannedIP
    with SessionLocal() as db:
        query = db.query(Banned).filter(Banned.active.is_(True))
        if ban_id is not None:
            query = query.filter(Banned.id == ban_id)
        else:
            query = query.filter(Banned.ip_hmac == protection.ip_fingerprint(address or ""))
        rows = query.all()
        if not rows:
            raise RecordNotFoundError(ip=ip, message="Nincs ilyen érvényes tiltás.", extra={})
        fingerprints = {row.ip_hmac for row in rows}
        for row in rows:
            row.active, row.unban_at = False, _now()
            audit.record(db, AuditAction.IP_UNBANNED, actor=actor_id, target_type="ip_ban", target_id=row.id)
        db.commit()
    for fingerprint in fingerprints:
        ip_ban.forget_cached(fingerprint)
    return len(rows)


def list_bans(limit: int, offset: int) -> list[dict[str, Any]]:
    """Az érvényes tiltások. Az IP-cím nincs benne: az app nem tudja visszafejteni."""
    Banned = banned_ip_model.BannedIP
    with SessionLocal() as db:
        rows = db.query(Banned).filter(
            Banned.active.is_(True), or_(Banned.expires_at.is_(None), Banned.expires_at > _now())
        ).order_by(Banned.created_at.desc()).limit(limit).offset(offset).all()
        return [{"ban_id": row.id, "reason": row.reason, "scope": row.scope, "automatic": row.banned_by is None,
                 "created_at": row.created_at, "expires_at": row.expires_at} for row in rows]
