"""Belépésvédelem: ideiglenes zárolás a hibás próbálkozások után, és az IP-k lenyomata.

A számlálók Redisben vannak, a beírt e-mail-cím és az IP helyett HMAC-kulccsal. Bekapcsolva akkor van, ha
`BAN_HMAC_KEY` meg van adva. Az admin által kézzel zárolt fiókot az adatbázis tartja, az mindig érvényes.

- (fiók + IP): 5 hiba után 15 perc, ismétlődve duplázódik, legfeljebb 24 óra.
- teljes fiók: 10 hiba után csak lassítás, legfeljebb 15 perc; a megbízható eszközt ez nem tartja fel.
"""
import datetime
import hashlib
import ipaddress
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import or_

from audit_jobs import crypto
from core import config, logger
from db.session import SessionLocal
from models import devices_model
from models.security import locked_users_model

PAIR_LIMIT = 5
PAIR_BASE_SECONDS = 15 * 60
PAIR_MAX_SECONDS = 24 * 60 * 60
ACCOUNT_LIMIT = 10
ACCOUNT_BASE_SECONDS = 30
ACCOUNT_MAX_SECONDS = 15 * 60
COUNT_WINDOW = 60 * 60
TRUSTED_DEVICE_DAYS = 90


def enabled() -> bool:
    return bool(config.BAN_HMAC_KEY)


@lru_cache(maxsize=1)
def client() -> redis.Redis:
    """Közös kapcsolatkészlet; rövid időkorláttal, mert minden kérés átmehet rajta."""
    return redis.Redis(host=config.REDIS_HOST, port=int(config.REDIS_PORT), socket_connect_timeout=0.5,
                       socket_timeout=0.5, retry=Retry(NoBackoff(), 1), decode_responses=True)


def ip_fingerprint(ip: str) -> bytes | None:
    """IPv4-nél a cím, IPv6-nál a /64 előtag lenyomata. Nem IP bemenetre `None`."""
    try:
        return crypto.ip_hmac(config.BAN_HMAC_KEY, ip)
    except ValueError:
        return None


def email_fingerprint(email: str) -> str:
    return hashlib.blake2b(email.strip().lower().encode(), key=bytes.fromhex(config.BAN_HMAC_KEY)[:32],
                           digest_size=16).hexdigest()


def seal(ip: str) -> bytes | None:
    """Visszafejthető másolat csak akkor, ha van nyilvános kulcs; a privát kulcs nincs az appban."""
    if not config.AUDIT_IP_PUBLIC_KEY:
        return None
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return None
    return crypto.seal_ip(config.AUDIT_IP_PUBLIC_KEY, ip)


def _unavailable(exc: Exception) -> None:
    logger.warning(False, {"event": "LoginProtectionRedisDown", "error_type": type(exc).__name__},
                   "A Redis nem elérhető, a belépésvédelem számlálói nem működnek.")


@dataclass
class Keys:
    """Egy fiók (beírt e-mail) és IP Redis-kulcsai. A `generation` léptetése minden korábbit érvénytelenít."""

    account: str
    pair: str

    @classmethod
    def of(cls, connection: redis.Redis, email: str, ip: str) -> "Keys":
        name = email_fingerprint(email)
        generation = connection.get(f"login:gen:{name}") or "0"
        source = ip_fingerprint(ip)
        account = f"login:{name}:{generation}"
        return cls(account, f"{account}:{source.hex() if source else '-'}")


def reset(email: str) -> None:
    """Az automatikus zárolások feloldása (jelszó-visszaállítás, admin feloldás)."""
    if not enabled():
        return
    try:
        connection = client()
        key = f"login:gen:{email_fingerprint(email)}"
        connection.incr(key)
        connection.expire(key, 2 * PAIR_MAX_SECONDS)
    except redis.RedisError as exc:
        _unavailable(exc)


def is_trusted_device(user_id: UUID, device_token: str | None) -> bool:
    if not device_token:
        return False
    since = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=TRUSTED_DEVICE_DAYS)
    Devices = devices_model.Devices
    with SessionLocal() as db:
        return db.query(Devices.id).filter(
            Devices.name == hashlib.sha256(device_token.encode()).hexdigest(), Devices.user_id == user_id,
            Devices.safe_device.is_(True), Devices.last_authentication > since).first() is not None


def admin_locked(user_id: UUID) -> bool:
    Locked = locked_users_model.LockedUsers
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as db:
        return db.query(Locked.id).filter(
            Locked.user_id == user_id, Locked.lifted_at.is_(None),
            or_(Locked.expires_at.is_(None), Locked.expires_at > now)).first() is not None


def is_locked(ip: str, email: str, user_id: UUID | None, device_token: str | None = None) -> bool:
    """Ismeretlen e-mailre is ugyanúgy számol, hogy a válaszból ne derüljön ki a fiók létezése."""
    if user_id is not None and admin_locked(user_id):
        return True
    if not enabled():
        return False
    try:
        connection = client()
        keys = Keys.of(connection, email, ip)
        if connection.exists(f"{keys.pair}:lock"):
            return True
        if not connection.exists(f"{keys.account}:lock"):
            return False
    except redis.RedisError as exc:
        _unavailable(exc)
        return False
    return user_id is None or not is_trusted_device(user_id, device_token)


def _count(connection: redis.Redis, key: str, ttl: int) -> int:
    value = int(connection.incr(key))  # pyright: ignore[reportArgumentType]
    if value == 1:
        connection.expire(key, ttl)
    return value


def register_failure(ip: str, email: str) -> int:
    """Egy hibás próbálkozás. Visszatérés: az újonnan indult pár-zárolás hossza másodpercben, vagy 0."""
    if not enabled():
        return 0
    try:
        connection = client()
        keys = Keys.of(connection, email, ip)
        failures = _count(connection, f"{keys.account}:fails", COUNT_WINDOW)
        if failures >= ACCOUNT_LIMIT:
            delay = min(ACCOUNT_BASE_SECONDS * 2 ** min(failures - ACCOUNT_LIMIT, 10), ACCOUNT_MAX_SECONDS)
            connection.set(f"{keys.account}:lock", "1", ex=delay)
        if _count(connection, f"{keys.pair}:fails", COUNT_WINDOW) < PAIR_LIMIT:
            return 0
        connection.delete(f"{keys.pair}:fails")
        level = _count(connection, f"{keys.pair}:level", PAIR_MAX_SECONDS)
        seconds = min(PAIR_BASE_SECONDS * 2 ** min(level - 1, 10), PAIR_MAX_SECONDS)
        connection.set(f"{keys.pair}:lock", "1", ex=seconds)
        return seconds
    except redis.RedisError as exc:
        _unavailable(exc)
        return 0


def claim_notification(user_id: UUID) -> bool:
    """Óránként legfeljebb egy levél fiókonként, akárhány IP-ről jön a próbálkozás."""
    try:
        return bool(client().set(f"login:mailed:{user_id}", "1", ex=60 * 60, nx=True))
    except redis.RedisError as exc:
        _unavailable(exc)
        return False


def register_success(ip: str, email: str) -> None:
    """Csak a saját (fiók + IP) számlálót törli: az elosztott próbálkozás számlálója megmarad."""
    if not enabled():
        return
    try:
        connection = client()
        keys = Keys.of(connection, email, ip)
        connection.delete(f"{keys.pair}:fails", f"{keys.pair}:level")
    except redis.RedisError as exc:
        _unavailable(exc)
