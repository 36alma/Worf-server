"""Band 1 — OAuth core: PKCE (RFC 7636) és a Redis authorization-request/code tár."""
import importlib

from conftest import _prepare_env

_prepare_env()

pkce = importlib.import_module("services.oauth.pkce")
store = importlib.import_module("services.oauth.store")


# --------------------------------------------------------------------------- #
# PKCE (RFC 7636)
# --------------------------------------------------------------------------- #
# RFC 7636 Appendix B hivatalos tesztvektor.
_RFC_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
_RFC_CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_compute_s256_matches_rfc_vector():
    assert pkce.compute_s256_challenge(_RFC_VERIFIER) == _RFC_CHALLENGE


def test_verify_s256_accepts_correct_verifier():
    assert pkce.verify_s256(_RFC_VERIFIER, _RFC_CHALLENGE) is True


def test_verify_s256_rejects_wrong_verifier():
    wrong = "x" * 43
    assert pkce.verify_s256(wrong, _RFC_CHALLENGE) is False


def test_verify_s256_rejects_malformed_verifier():
    assert pkce.verify_s256("too-short", _RFC_CHALLENGE) is False


def test_code_verifier_format():
    assert pkce.is_valid_code_verifier(_RFC_VERIFIER) is True
    assert pkce.is_valid_code_verifier("a" * 42) is False        # túl rövid
    assert pkce.is_valid_code_verifier("a" * 129) is False       # túl hosszú
    assert pkce.is_valid_code_verifier("bad char!" + "a" * 40) is False


def test_code_challenge_format():
    assert pkce.is_valid_code_challenge(_RFC_CHALLENGE) is True
    assert pkce.is_valid_code_challenge("short") is False
    assert pkce.is_valid_code_challenge("=" * 43) is False        # nem base64url


# --------------------------------------------------------------------------- #
# Redis store (fake redis)
# --------------------------------------------------------------------------- #
class _FakeRedis:
    def __init__(self):
        self.d: dict = {}

    def setex(self, key, ttl, val):
        self.d[key] = val

    def get(self, key):
        return self.d.get(key)

    def getdel(self, key):
        return self.d.pop(key, None)

    def delete(self, key):
        self.d.pop(key, None)

    def exists(self, key):
        return 1 if key in self.d else 0

    def set(self, key, val, nx=False, ex=None):
        if nx and key in self.d:
            return None
        self.d[key] = val
        return True


def test_authorization_request_roundtrip(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    data = {"client_id": "c", "redirect_uri": "https://cb", "code_challenge": "x"}
    rid = store.create_authorization_request(data)
    assert store.get_authorization_request(rid) == data
    store.delete_authorization_request(rid)
    assert store.get_authorization_request(rid) is None


def test_authorization_code_is_single_use(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    data = {"user_id": "u", "client_id": "c", "scope": "task.read"}
    code = store.create_authorization_code(data, ttl_seconds=60)
    assert store.consume_authorization_code(code) == data
    # SECURITY: második beváltás nem sikerülhet.
    assert store.consume_authorization_code(code) is None


def test_missing_request_and_code_return_none(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    assert store.get_authorization_request("nope") is None
    assert store.consume_authorization_code("nope") is None


# --------------------------------------------------------------------------- #
# CIMD cache + denylist (services/oauth/cimd.py, 1. fázis — izolált, még be nem kötött)
# --------------------------------------------------------------------------- #

def test_cimd_cache_roundtrip(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    url = "https://client.example/oauth-client.json"
    assert store.cimd_get_cached(url) is None
    store.cimd_cache_put(url, {"client_name": "Test"}, ttl_seconds=3600)
    assert store.cimd_get_cached(url) == {"client_name": "Test"}


def test_cimd_denylist_roundtrip(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    url = "https://evil.example/oauth-client.json"
    assert store.cimd_is_denied(url) is False
    store.cimd_deny(url)
    assert store.cimd_is_denied(url) is True
    store.cimd_undeny(url)
    assert store.cimd_is_denied(url) is False


def test_cimd_deny_evicts_cache(monkeypatch):
    monkeypatch.setattr(store, "_redis", _FakeRedis())
    url = "https://client.example/oauth-client.json"
    store.cimd_cache_put(url, {"client_name": "Test"}, ttl_seconds=3600)
    store.cimd_deny(url)
    # a tiltás azonnal érvénybe lép — a cache-elt (esetleg elavult) bejegyzés se maradhat
    assert store.cimd_get_cached(url) is None
