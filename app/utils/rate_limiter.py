from pyrate_limiter import Limiter, Duration, Rate
from fastapi_limiter.depends import RateLimiter


def rate_limit(times: int, minutes: int) -> RateLimiter:
    return RateLimiter(limiter=Limiter(Rate(times, Duration.MINUTE * minutes)))
