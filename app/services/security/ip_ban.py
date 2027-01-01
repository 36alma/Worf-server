"""IP-tiltás: a forrás az adatbázis, a Redis csak gyorsítótár. IPv6-nál a /64 előtag a kulcs.

A kézi tiltás minden kérésre érvényes. Az automatikus csak a belépési végpontokra, hogy egy közös IP
(iskola, iroda) mögött a már bejelentkezett felhasználók tovább dolgozhassanak.
"""
import datetime
import ipaddress
import os
from uuid import UUID

import redis
from sqlalchemy import or_

from core import config, logger
from db.session import SessionLocal
from models.security import banned_ip_model
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.security import protection
from utils.ip import _is_trusted_proxy  # pyright: ignore[reportPrivateUsage]

SCOPE_ALL, SCOPE_LOGIN = "all", "login"
AUTO_SECONDS = 60 * 60
AUTO_WINDOW = 15 * 60
CACHE_SECONDS = 60


def _allowlisted(ip: str) -> bool:
    """A megbízható proxy, a saját gép és az `IP_BAN_ALLOWLIST` hálózatai nem tilthatók."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return True
    if address.is_loopback or _is_trusted_proxy(ip):
        return True
    for item in os.getenv("IP_BAN_ALLOWLIST", "").split(","):
        try:
            if item.strip() and address in ipaddress.ip_network(item.strip(), strict=False):
                return True
        except ValueError:
            logger.warning(False, {"event": "BadAllowlistEntry"}, "Érvénytelen IP_BAN_ALLOWLIST bejegyzés.")
    return False


def _cache_key(fingerprint: bytes) -> str:
    return f"ban:{fingerprint.hex()}"


def _from_database(fingerprint: bytes) -> str:
    Banned = banned_ip_model.BannedIP
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as db:
        scopes = {row[0] for row in db.query(Banned.scope).filter(
            Banned.ip_hmac == fingerprint, Banned.active.is_(True),
            or_(Banned.expires_at.is_(None), Banned.expires_at > now)).all()}
    return SCOPE_ALL if SCOPE_ALL in scopes else SCOPE_LOGIN if scopes else ""


def ban_scope(ip: str) -> str:
    """"", `login` vagy `all`. Adatbázis-hibát továbbad: a hívó dönti el, mit enged át."""
    fingerprint = protection.ip_fingerprint(ip)
    if fingerprint is None or _allowlisted(ip):
        return ""
    connection = protection.client()
    try:
        cached = connection.get(_cache_key(fingerprint))
        if cached is not None:
            return str(cached)
    except redis.RedisError:
        return _from_database(fingerprint)
    scope = _from_database(fingerprint)
    try:
        connection.set(_cache_key(fingerprint), scope, ex=CACHE_SECONDS)
    except redis.RedisError:
        pass  # gyorsítótár nélkül a következő kérés is az adatbázist kérdezi
    return scope


def forget_cached(fingerprint: bytes) -> None:
    try:
        protection.client().delete(_cache_key(fingerprint))
    except redis.RedisError as exc:
        logger.warning(False, {"error_type": type(exc).__name__}, "A tiltás gyorsítótára nem törölhető.")


def ban(ip: str, reason: str, expires_at: datetime.datetime, scope: str, banned_by: UUID | None = None) -> UUID:
    """Új tiltás. Az `ip` a tiltandó cím; allowlistes címre `ValueError`."""
    fingerprint = protection.ip_fingerprint(ip)
    if fingerprint is None or _allowlisted(ip):
        raise ValueError("Ez a cím nem tiltható (hibás, megbízható proxy vagy kivétellistás).")
    with SessionLocal() as db:
        row = banned_ip_model.BannedIP(
            ip_hmac=fingerprint, ip_sealed=protection.seal(ip), reason=reason, expires_at=expires_at,
            scope=scope, banned_by=banned_by)
        db.add(row)
        db.flush()
        audit.record(db, AuditAction.IP_BANNED, target_type="ip_ban", target_id=row.id, actor=banned_by,
                     actor_type=None if banned_by else "system")
        db.commit()
        ban_id = row.id
    forget_cached(fingerprint)
    return ban_id


def register_failed_account(ip: str, email: str) -> None:
    """Ha egy IP-ről 15 percen belül sok különböző fiókra jön hiba, ideiglenes belépés-tiltás."""
    if not protection.enabled() or _allowlisted(ip):
        return
    fingerprint = protection.ip_fingerprint(ip)
    if fingerprint is None:
        return
    key = f"ban:accounts:{fingerprint.hex()}"
    try:
        connection = protection.client()
        connection.sadd(key, protection.email_fingerprint(email))
        if connection.scard(key) == 1:
            connection.expire(key, AUTO_WINDOW)
        if int(connection.scard(key)) < config.LOGIN_BAN_ACCOUNT_THRESHOLD:  # pyright: ignore[reportArgumentType]
            return
        connection.delete(key)
    except redis.RedisError as exc:
        protection._unavailable(exc)  # pyright: ignore[reportPrivateUsage]
        return
    expires = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(seconds=AUTO_SECONDS)
    ban(ip, "auto_many_accounts", expires, SCOPE_LOGIN)
