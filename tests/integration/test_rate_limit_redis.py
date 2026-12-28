"""A rate limit közös a folyamatok között (regresszió: memóriában számolt, így workerenként többszöröződött)."""
import importlib
import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

limiter_mod = importlib.import_module("utils.rate_limiter")


@pytest.fixture(autouse=True)
def redis(_rate_limit_in_memory, monkeypatch):
    try:
        limiter_mod._redis.ping()
    except limiter_mod.sync_redis.RedisError:
        pytest.skip("Nincs elérhető Redis")
    monkeypatch.setattr(limiter_mod._SharedLimiter, "_redis_down_until", 0.0)
    return limiter_mod._redis


def test_two_processes_share_the_user_budget():
    """Két külön limiter példány = két worker: csak a Redis közös bennük."""
    key = str(uuid.uuid4())
    first, second = (limiter_mod._SharedLimiter("teszt", 3, 1) for _ in range(2))
    assert [first.acquire(key), second.acquire(key), first.acquire(key)] == [True, True, True]
    assert not first.acquire(key)
    assert not second.acquire(key)
    assert second.acquire(str(uuid.uuid4()))


def test_two_processes_share_the_endpoint_budget():
    path = f"/{uuid.uuid4()}"

    def worker() -> TestClient:
        app = FastAPI()

        @app.get(path + "/{name}", dependencies=[Depends(limiter_mod.rate_limit(2, 1))])
        def thing(name: str):
            return {"name": name}

        return TestClient(app, client=("198.51.100.7", 1000))

    first, second = worker(), worker()
    codes = [client.get(f"{path}/{i}").status_code for i, client in enumerate((first, second, first, second))]
    assert codes == [200, 200, 429, 429]


def test_the_window_slides_and_the_key_expires(redis):
    limiter = limiter_mod._SharedLimiter("teszt", 1, 1)
    limiter._window_ms = 300
    key = str(uuid.uuid4())
    assert limiter.acquire(key)
    assert not limiter.acquire(key)
    assert 0 < redis.pttl(limiter._prefix + key) <= 300
    limiter_mod.time.sleep(0.4)
    assert not redis.exists(limiter._prefix + key)
    assert limiter.acquire(key)
