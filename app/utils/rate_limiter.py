import ipaddress
import secrets
import time

import redis as sync_redis
from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from starlette.responses import Response
from fastapi_limiter.callback import default_callback  # pyright: ignore[reportUnknownVariableType]
from pyrate_limiter import BucketFactory, Duration, InMemoryBucket, Limiter, Rate, RateItem
from fastapi_limiter.depends import RateLimiter
from redis.backoff import NoBackoff
from redis.retry import Retry

from core import RateLimitError, config, logger
from utils.ip import get_client_ip

# Minden kérés átmegy rajta, ezért rövid az időkorlát: egy lassú Redis ne tartsa fel az API-t.
_redis = sync_redis.Redis(
    host=config.REDIS_HOST,
    port=int(config.REDIS_PORT),
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
    retry=Retry(NoBackoff(), 1),
)

# Csúszó ablak, atomi: a lejártak törlése, számolás és beírás egy lépésben. A Redis óráját használja,
# így a replikák eltérő órája nem számít. A kulcs az ablak végén magától lejár.
_ACQUIRE = _redis.register_script("""
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    return 0
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return 1
""")


async def client_key(request: Request) -> str:
    """A rate limit kulcsa: a kliens IP-je, a megbízható proxykat figyelembe véve.

    IPv6 esetén a /64 hálózat (egy kliens általában egy egész /64-gyel rendelkezik). Az útvonal
    szándékosan nincs benne: minden végpontnak saját limitere van, a path paraméterek pedig
    (pl. letöltési token) nem nyithatnak új keretet."""
    if request.client is None:
        return "unknown"
    raw = get_client_ip(request)
    try:
        address = ipaddress.ip_address(raw)
    except ValueError:
        return request.client.host
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((int(address), 64), strict=False))
    return str(address)


async def _endpoint_key(request: Request) -> str:
    """Végpont + kliens. Az útvonal sablonja kell (`/dl/{token}`), nem a konkrét URL, lásd `client_key`."""
    path = getattr(request.scope.get("route"), "path", "")
    return f"{request.method}:{path}:{await client_key(request)}"


async def _rejected(request: Request, response: Response) -> None:
    from services.audit.writer import record_rate_limited
    await run_in_threadpool(record_rate_limited)
    await default_callback(request, response)  # type: ignore[no-untyped-call]  # 429-et dob


def rate_limit(times: int, minutes: int) -> RateLimiter:
    """Végpontonként és kliens IP-nként `times` kérés `minutes` percenként, az összes folyamatra együtt."""
    return RateLimiter(
        limiter=_SharedLimiter("ip", times, minutes), identifier=_endpoint_key, callback=_rejected)


class _BucketPerKey(BucketFactory):
    """Kulcsonként külön keret. (Az egyetlen `Rate`-ből épített `Limiter` minden kulcsot közös keretbe számol.)"""

    _SWEEP_AT = 1024

    def __init__(self, rate: Rate) -> None:
        self._rate = rate
        self._buckets: dict[str, InMemoryBucket] = {}
        self._sweep_at = self._SWEEP_AT

    def wrap_item(self, name: str, weight: int = 1) -> RateItem:
        return RateItem(name, time.monotonic_ns() // 1_000_000, weight=weight)

    def get(self, item: RateItem) -> InMemoryBucket:
        bucket = self._buckets.get(item.name)
        if bucket is None:
            if len(self._buckets) >= self._sweep_at:
                self._evict_idle(item.timestamp)
            bucket = InMemoryBucket([self._rate])
            self.schedule_leak(bucket)
            self._buckets[item.name] = bucket
        return bucket

    def _evict_idle(self, now_ms: int) -> None:
        """A lejárt (üres) keretek törlése, hogy a kulcsok (IP-k) ne gyűljenek a memóriában."""
        for key, bucket in list(self._buckets.items()):
            bucket.leak(now_ms)
            if bucket.count() == 0:
                self.dispose(bucket)
                del self._buckets[key]
        self._sweep_at = max(self._SWEEP_AT, 2 * len(self._buckets))


class _SharedLimiter(Limiter):
    """Redisben számolt keret, hogy több worker vagy replika ne többszörözze a limitet.

    Ha a Redis nem elérhető, folyamatonkénti memóriás keretre vált: az API él tovább, de limit nélkül
    (pl. a 2FA kódok próbálgatásánál) akkor sem marad."""

    _RETRY_AFTER_SECONDS = 5.0
    _redis_down_until = 0.0  # közös az összes limiternek, hogy kieséskor ne mindegyik várja ki az időkorlátot

    def __init__(self, name: str, times: int, minutes: int) -> None:
        rate = Rate(times, Duration.MINUTE * minutes)
        super().__init__(_BucketPerKey(rate))
        self._times = times
        self._window_ms = int(rate.interval)
        self._prefix = f"rate_limit:{name}:{times}/{minutes}m:"

    def acquire(self, key: str) -> bool:
        if time.monotonic() >= _SharedLimiter._redis_down_until:
            try:
                return bool(_ACQUIRE(
                    keys=[self._prefix + key], args=[self._times, self._window_ms, secrets.token_hex(8)]))
            except sync_redis.RedisError as e:
                _SharedLimiter._redis_down_until = time.monotonic() + self._RETRY_AFTER_SECONDS
                logger.warning(ip=False, extra={"error_type": type(e).__name__, "error_message": str(e)},
                               msg="A Redis nem elérhető, a rate limit átmenetileg folyamatonként számol")
        return bool(self.try_acquire(key, blocking=False))

    async def try_acquire_async(
        self, name: str = "pyrate", weight: int = 1, blocking: bool = True, timeout: int | float = -1,
    ) -> bool:
        """A `RateLimiter` függőség ezt hívja; sosem várakozik, és nem blokkolja az event loopot."""
        return await run_in_threadpool(self.acquire, name)


class UserRateLimit:
    """Felhasználónkénti keret, pl. gépelés közbeni kereséshez: a `rate_limit` függőség IP-nkénti, így egy közös
    IP mögötti (iskola, iroda) felhasználók egymás keretét használnák.

    A token ellenőrzése UTÁN kell hívni, a felhasználó azonosítójával; így a kulcsok száma is korlátos.
    A `name` a keret neve a Redisben: az azonos nevű (és rátájú) keretek közösek."""

    def __init__(self, name: str, times: int, minutes: int) -> None:
        self._limiter = _SharedLimiter(name, times, minutes)

    def check(self, ip: str, key: str) -> None:
        if not self._limiter.acquire(key):
            from services.audit.writer import record_rate_limited  # késői import: a writer a db réteget tölti be
            record_rate_limited()
            raise RateLimitError(ip=ip, message="A felhasználó túllépte a kérések keretét.", extra={"user_id": key})
