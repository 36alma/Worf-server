"""A `rate_limit` függőség kerete kliens IP-nkénti (regresszió: közös volt, egy kliens mindenkit kizárhatott)."""
import asyncio
import importlib

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from conftest import _prepare_env

_prepare_env()

limiter_mod = importlib.import_module("utils.rate_limiter")
ip_mod = importlib.import_module("utils.ip")


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/thing/{name}", dependencies=[Depends(limiter_mod.rate_limit(3, 5))])
    def thing(name: str):
        return {"name": name}

    return app


def test_one_client_cannot_exhaust_the_limit_of_another():
    app = _app()
    attacker = TestClient(app, client=("198.51.100.7", 1000))
    victim = TestClient(app, client=("203.0.113.9", 1000))
    assert [attacker.get("/thing/a").status_code for _ in range(4)] == [200, 200, 200, 429]
    assert victim.get("/thing/a").status_code == 200


def test_path_parameter_and_spoofed_header_do_not_open_a_new_budget():
    client = TestClient(_app(), client=("198.51.100.8", 1000))
    codes = [client.get(f"/thing/{i}", headers={"X-Forwarded-For": f"10.9.8.{i}"}).status_code for i in range(4)]
    assert codes == [200, 200, 200, 429]


def _request(peer, headers=()):
    from starlette.requests import Request
    return Request({"type": "http", "client": (peer, 1), "path": "/",
                    "headers": [(k.lower().encode(), v.encode()) for k, v in headers]})


@pytest.mark.parametrize("peer, expected", [
    ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
    ("2001:db8:1:2:ffff::9", "2001:db8:1:2::/64"),
    ("::ffff:192.0.2.4", "192.0.2.4"),
])
def test_ipv6_clients_are_grouped(peer, expected):
    assert asyncio.run(limiter_mod.client_key(_request(peer))) == expected


def test_forwarded_for_uses_the_hop_added_by_the_trusted_proxy(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")
    request = _request("10.0.0.1", [("X-Forwarded-For", "1.2.3.4, 198.51.100.20")])
    assert ip_mod.get_client_ip(request) == "198.51.100.20"


def test_cf_connecting_ip_does_not_open_a_new_budget_behind_a_trusted_proxy(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")
    client = TestClient(_app(), client=("10.0.0.1", 1000))
    codes = [client.get("/thing/a", headers={"X-Forwarded-For": "198.51.100.21", "CF-Connecting-IP": f"10.9.8.{i}"}
                        ).status_code for i in range(4)]
    assert codes == [200, 200, 200, 429]


def test_cf_connecting_ip_is_ignored_without_forwarded_for(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")
    assert ip_mod.get_client_ip(_request("10.0.0.1", [("CF-Connecting-IP", "1.2.3.4")])) == "10.0.0.1"


def test_client_behind_cloudflare_and_a_local_proxy_is_found(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1,173.245.48.0/20")
    request = _request("10.0.0.1", [("X-Forwarded-For", "1.2.3.4, 198.51.100.22, 173.245.48.5")])
    assert ip_mod.get_client_ip(request) == "198.51.100.22"


def test_forwarded_for_in_separate_header_lines(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")
    request = _request("10.0.0.1", [("X-Forwarded-For", "1.2.3.4"), ("X-Forwarded-For", "198.51.100.23")])
    assert ip_mod.get_client_ip(request) == "198.51.100.23"


def test_idle_buckets_are_evicted():
    factory = limiter_mod._BucketPerKey(limiter_mod.Rate(1, 1000))
    factory._sweep_at = 2
    for key in ("a", "b"):
        factory.get(factory.wrap_item(key)).put(limiter_mod.RateItem(key, -10_000))
    factory.get(factory.wrap_item("c"))
    assert set(factory._buckets) == {"c"}


def test_redis_outage_falls_back_to_a_local_limit(monkeypatch):
    calls = []

    def broken(keys, args):
        calls.append(keys)
        raise limiter_mod.sync_redis.ConnectionError("nincs redis")

    monkeypatch.setattr(limiter_mod, "_ACQUIRE", broken)
    monkeypatch.setattr(limiter_mod._SharedLimiter, "_redis_down_until", 0.0)
    limiter = limiter_mod._SharedLimiter("teszt", 2, 1)
    assert [limiter.acquire("a") for _ in range(3)] == [True, True, False]
    assert len(calls) == 1  # kiesés alatt nem próbálkozik minden kérésnél újra
