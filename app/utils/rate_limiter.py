import ipaddress
import time

from fastapi import Request
from pyrate_limiter import BucketFactory, Duration, InMemoryBucket, Limiter, Rate, RateItem
from fastapi_limiter.depends import RateLimiter

from core import RateLimitError
from utils.ip import get_client_ip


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


def rate_limit(times: int, minutes: int) -> RateLimiter:
    """Végpontonként és kliens IP-nként `times` kérés `minutes` percenként."""
    return RateLimiter(
        limiter=Limiter(_BucketPerKey(Rate(times, Duration.MINUTE * minutes))),
        identifier=client_key,
    )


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


class UserRateLimit:
    """Felhasználónkénti keret, pl. gépelés közbeni kereséshez: a `rate_limit` függőség IP-nkénti, így egy közös
    IP mögötti (iskola, iroda) felhasználók egymás keretét használnák.

    A token ellenőrzése UTÁN kell hívni, a felhasználó azonosítójával; így a kulcsok száma is korlátos."""

    def __init__(self, times: int, minutes: int) -> None:
        self._limiter = Limiter(_BucketPerKey(Rate(times, Duration.MINUTE * minutes)))

    def check(self, ip: str, key: str) -> None:
        if not self._limiter.try_acquire(key, blocking=False):
            raise RateLimitError(ip=ip, message="A felhasználó túllépte a kérések keretét.", extra={"user_id": key})
