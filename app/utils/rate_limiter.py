import time

from pyrate_limiter import BucketFactory, Duration, InMemoryBucket, Limiter, Rate, RateItem
from fastapi_limiter.depends import RateLimiter

from core import RateLimitError


def rate_limit(times: int, minutes: int) -> RateLimiter:
    return RateLimiter(limiter=Limiter(Rate(times, Duration.MINUTE * minutes)))


class _BucketPerKey(BucketFactory):
    """Kulcsonként külön keret. (Az egyetlen `Rate`-ből épített `Limiter` minden kulcsot közös keretbe számol.)"""

    def __init__(self, rate: Rate) -> None:
        self._rate = rate
        self._buckets: dict[str, InMemoryBucket] = {}

    def wrap_item(self, name: str, weight: int = 1) -> RateItem:
        return RateItem(name, time.monotonic_ns() // 1_000_000, weight=weight)

    def get(self, item: RateItem) -> InMemoryBucket:
        bucket = self._buckets.get(item.name)
        if bucket is None:
            bucket = InMemoryBucket([self._rate])
            self.schedule_leak(bucket)
            self._buckets[item.name] = bucket
        return bucket


class UserRateLimit:
    """Felhasználónkénti keret olyan végponthoz, amelyet egy ember gyorsan egymás után hív (pl. gépelés közbeni
    keresés). A `rate_limit` függőség kerete közös: ott egy aktív felhasználó a többiekét is elhasználná.

    A token ellenőrzése UTÁN kell hívni, a felhasználó azonosítójával; így a kulcsok száma is korlátos."""

    def __init__(self, times: int, minutes: int) -> None:
        self._limiter = Limiter(_BucketPerKey(Rate(times, Duration.MINUTE * minutes)))

    def check(self, ip: str, key: str) -> None:
        if not self._limiter.try_acquire(key, blocking=False):
            raise RateLimitError(ip=ip, message="A felhasználó túllépte a kérések keretét.", extra={"user_id": key})
