"""services.oauth.cimd (SSRF-védett fetch + dokumentum-validáció + cache/denylist
orchestráció). `OAUTH_CIMD_ENABLED` alapból false — ezek a tesztek a modult
elszigetelten fedik le, a flag tényleges élő hatásától függetlenül."""
import importlib
import socket as socket_module
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

cimd = importlib.import_module("services.oauth.cimd")
dcr = importlib.import_module("services.oauth.dcr")
store = importlib.import_module("services.oauth.store")


# --------------------------------------------------------------------------- #
# is_cimd_client_id — a DCR/kézi UUID-k és a CIMD URL-ek diszjunktak
# --------------------------------------------------------------------------- #

def test_is_cimd_client_id_accepts_https_url():
    assert cimd.is_cimd_client_id("https://client.example/oauth-client.json") is True


def test_is_cimd_client_id_rejects_uuid():
    assert cimd.is_cimd_client_id("22222222-2222-2222-2222-222222222222") is False


def test_is_cimd_client_id_rejects_non_https_scheme():
    assert cimd.is_cimd_client_id("http://client.example/oauth-client.json") is False


def test_is_cimd_client_id_rejects_url_without_host():
    assert cimd.is_cimd_client_id("https://") is False


# --------------------------------------------------------------------------- #
# SSRF: _is_public_ip
# --------------------------------------------------------------------------- #

def test_is_public_ip_rejects_private_v4():
    assert cimd._is_public_ip("10.0.0.1") is False
    assert cimd._is_public_ip("192.168.1.1") is False
    assert cimd._is_public_ip("172.16.0.1") is False


def test_is_public_ip_rejects_loopback():
    assert cimd._is_public_ip("127.0.0.1") is False
    assert cimd._is_public_ip("::1") is False


def test_is_public_ip_rejects_link_local():
    assert cimd._is_public_ip("169.254.1.1") is False
    assert cimd._is_public_ip("fe80::1") is False


def test_is_public_ip_rejects_multicast_and_unspecified():
    assert cimd._is_public_ip("224.0.0.1") is False
    assert cimd._is_public_ip("0.0.0.0") is False


def test_is_public_ip_accepts_public_addresses():
    assert cimd._is_public_ip("8.8.8.8") is True
    assert cimd._is_public_ip("1.1.1.1") is True
    assert cimd._is_public_ip("2606:4700:4700::1111") is True  # publikus IPv6 (Cloudflare)


# --------------------------------------------------------------------------- #
# SSRF: _resolve_public_ip (mockolt DNS)
# --------------------------------------------------------------------------- #

def _fake_addrinfo(*ips):
    return [
        (socket_module.AF_INET, socket_module.SOCK_STREAM, 6, "", (ip, 443))
        for ip in ips
    ]


def test_resolve_public_ip_returns_ip_when_all_public(monkeypatch):
    monkeypatch.setattr(
        cimd.socket, "getaddrinfo", lambda *a, **k: _fake_addrinfo("8.8.8.8"))
    assert cimd._resolve_public_ip("client.example", 443) == "8.8.8.8"


def test_resolve_public_ip_rejects_if_any_address_is_private(monkeypatch):
    # egy hostname, ami publikus ÉS belső címet is visszaad -> a teljes host elutasítva
    monkeypatch.setattr(
        cimd.socket, "getaddrinfo",
        lambda *a, **k: _fake_addrinfo("8.8.8.8", "10.0.0.1"))
    assert cimd._resolve_public_ip("client.example", 443) is None


def test_resolve_public_ip_rejects_all_private(monkeypatch):
    monkeypatch.setattr(
        cimd.socket, "getaddrinfo", lambda *a, **k: _fake_addrinfo("127.0.0.1"))
    assert cimd._resolve_public_ip("client.example", 443) is None


def test_resolve_public_ip_returns_none_on_dns_failure(monkeypatch):
    def _raise(*a, **k):
        raise socket_module.gaierror("no such host")
    monkeypatch.setattr(cimd.socket, "getaddrinfo", _raise)
    assert cimd._resolve_public_ip("nonexistent.example", 443) is None


def test_is_public_ip_recognizes_ipv4_mapped_ipv6_loopback():
    # ismert SSRF-bypass technika más nyelvek/könyvtárak IP-szűrőinél — a Python
    # ipaddress modulja ezt már helyesen kezeli, de expliciten teszteljük (regresszió-védelem).
    assert cimd._is_public_ip("::ffff:127.0.0.1") is False


# --------------------------------------------------------------------------- #
# Hibás/rosszindulatú port a client_id URL-ben -- SOSE crasheljen (2. fázisú audit-találat)
# --------------------------------------------------------------------------- #

def test_parts_use_allowed_port_accepts_none_and_443():
    from urllib.parse import urlsplit
    assert cimd._parts_use_allowed_port(urlsplit("https://client.example/doc.json")) is True
    assert cimd._parts_use_allowed_port(urlsplit("https://client.example:443/doc.json")) is True


def test_parts_use_allowed_port_rejects_other_port():
    from urllib.parse import urlsplit
    assert cimd._parts_use_allowed_port(urlsplit("https://client.example:8443/doc.json")) is False


def test_parts_use_allowed_port_rejects_non_numeric_port_without_raising():
    from urllib.parse import urlsplit
    parts = urlsplit("https://client.example:abc/doc.json")
    assert cimd._parts_use_allowed_port(parts) is False


def test_parts_use_allowed_port_rejects_out_of_range_port_without_raising():
    from urllib.parse import urlsplit
    parts = urlsplit("https://client.example:999999999999/doc.json")
    assert cimd._parts_use_allowed_port(parts) is False


def test_safe_fetch_json_rejects_malformed_port_without_raising(monkeypatch):
    monkeypatch.setattr(
        cimd, "_resolve_public_ip",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must reject before DNS")))
    # a lényeg: nem dob kivételt, hanem None-t ad
    assert cimd._safe_fetch_json("https://client.example:abc/doc.json") is None


# --------------------------------------------------------------------------- #
# DNS-rebinding védelem: _PinnedHTTPSConnection a pinned IP-re kapcsolódik,
# de az SNI/Host az eredeti hostname marad
# --------------------------------------------------------------------------- #

def test_pinned_https_connection_connects_to_pinned_ip_with_original_sni(monkeypatch):
    import time as time_module

    calls = {}

    class _FakeSocket:
        def settimeout(self, value):
            calls.setdefault("timeouts", []).append(value)

    def _fake_create_connection(address, timeout=None):
        calls["address"] = address
        return _FakeSocket()

    class _FakeSSLContext:
        def wrap_socket(self, sock, server_hostname=None):
            calls["server_hostname"] = server_hostname
            return sock

    monkeypatch.setattr(cimd.socket, "create_connection", _fake_create_connection)

    deadline = time_module.monotonic() + 3.0
    conn = cimd._PinnedHTTPSConnection("client.example", "8.8.8.8", 443, deadline)
    conn._ssl_context = _FakeSSLContext()
    conn.connect()

    assert calls["address"] == ("8.8.8.8", 443)
    assert calls["server_hostname"] == "client.example"
    # a determinisztikus (abszolút) timeout mindkétszer újraszámolódik (nyers socket +
    # TLS-wrap után), sosem 0/negatív.
    assert all(0 < t <= 3.0 for t in calls["timeouts"])


def test_remaining_never_returns_non_positive():
    import time as time_module
    past_deadline = time_module.monotonic() - 100
    assert cimd._remaining(past_deadline) > 0


# --------------------------------------------------------------------------- #
# Content-Type: pontos média-típus egyezés (2. fázisú audit-találat)
# --------------------------------------------------------------------------- #

class _FakeResponse:
    def __init__(self, status, content_type, body):
        self.status = status
        self._content_type = content_type
        self._body = body

    def getheader(self, name, default=""):
        return self._content_type if name == "Content-Type" else default

    def read(self, n):
        return self._body[:n]


def test_read_response_body_accepts_exact_json_content_type():
    resp = _FakeResponse(200, "application/json", b'{"a":1}')
    assert cimd._read_response_body(resp, max_bytes=1024) == b'{"a":1}'


def test_read_response_body_accepts_json_with_charset_param():
    resp = _FakeResponse(200, "application/json; charset=utf-8", b'{"a":1}')
    assert cimd._read_response_body(resp, max_bytes=1024) == b'{"a":1}'


def test_read_response_body_rejects_content_type_containing_json_as_substring():
    # a régi substring-alapú ellenőrzés ezt tévesen átengedte volna
    resp = _FakeResponse(200, "text/html; x=application/json", b"<html></html>")
    assert cimd._read_response_body(resp, max_bytes=1024) is None


def test_read_response_body_rejects_non_200_status():
    resp = _FakeResponse(302, "application/json", b'{"a":1}')
    assert cimd._read_response_body(resp, max_bytes=1024) is None


def test_read_response_body_rejects_oversized_body():
    resp = _FakeResponse(200, "application/json", b"x" * 100)
    assert cimd._read_response_body(resp, max_bytes=10) is None


# --------------------------------------------------------------------------- #
# _validate_document
# --------------------------------------------------------------------------- #

def _valid_doc(**over):
    doc = {
        "redirect_uris": ["https://client.example/callback"],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code"],
        "scope": "task.read",
        "client_name": "Test CIMD Client",
    }
    doc.update(over)
    return doc


def test_validate_document_accepts_well_formed_doc(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    url = "https://client.example/oauth-client.json"
    client = cimd._validate_document(_valid_doc(), url)
    assert client is not None
    assert client.client_id == url
    assert client.name == "Test CIMD Client"
    assert client.is_public is True
    assert client.redirect_uris == ["https://client.example/callback"]
    assert client.scopes == ["task.read"]
    assert isinstance(client.db_id, UUID)


def test_validate_document_is_deterministic_db_id(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    url = "https://client.example/oauth-client.json"
    c1 = cimd._validate_document(_valid_doc(), url)
    c2 = cimd._validate_document(_valid_doc(), url)
    assert c1.db_id == c2.db_id  # ugyanaz a client_id -> ugyanaz a szintetikus db_id


def test_validate_document_rejects_client_id_mismatch(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    doc = _valid_doc(client_id="https://attacker.example/other.json")
    result = cimd._validate_document(doc, "https://client.example/oauth-client.json")
    assert result is None


def test_validate_document_rejects_missing_redirect_uris(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    doc = _valid_doc(redirect_uris=None)
    assert cimd._validate_document(doc, "https://client.example/oauth-client.json") is None


def test_validate_document_rejects_private_key_jwt_without_jwks(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    doc = _valid_doc(token_endpoint_auth_method="private_key_jwt")
    assert cimd._validate_document(doc, "https://client.example/oauth-client.json") is None


# --------------------------------------------------------------------------- #
# fetch_client_metadata — orchestráció (cache -> denylist -> fetch -> validáció -> cache)
# --------------------------------------------------------------------------- #

_URL = "https://client.example/oauth-client.json"


def test_fetch_returns_none_when_disabled(monkeypatch):
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", False)
    monkeypatch.setattr(
        cimd, "_safe_fetch_json",
        lambda url: (_ for _ in ()).throw(AssertionError("must not fetch when disabled")))
    assert cimd.fetch_client_metadata(_URL) is None


def test_fetch_returns_none_for_non_cimd_client_id(monkeypatch):
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    assert cimd.fetch_client_metadata("22222222-2222-2222-2222-222222222222") is None


def test_fetch_returns_none_when_denylisted(monkeypatch):
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: True)
    monkeypatch.setattr(
        cimd, "_safe_fetch_json",
        lambda url: (_ for _ in ()).throw(AssertionError("must not fetch when denylisted")))
    assert cimd.fetch_client_metadata(_URL) is None


def test_fetch_returns_cached_client_without_fetching(monkeypatch):
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: False)
    cached_dict = cimd._loaded_client_to_dict(_build_client_for_cache())
    monkeypatch.setattr(store, "cimd_get_cached", lambda url: cached_dict)
    monkeypatch.setattr(
        cimd, "_safe_fetch_json",
        lambda url: (_ for _ in ()).throw(AssertionError("must not fetch on cache hit")))

    client = cimd.fetch_client_metadata(_URL)
    assert client is not None
    assert client.client_id == _URL


def _build_client_for_cache():
    from services.oauth.client_validation import LoadedClient
    return LoadedClient(
        db_id=UUID("33333333-3333-3333-3333-333333333333"),
        client_id=_URL, name="Cached Client", secret_hash=None,
        redirect_uris=["https://client.example/callback"],
        grant_types=["authorization_code"], scopes=["task.read"],
        token_endpoint_auth_method="none", is_public=True, jwks=None,
    )


def test_fetch_validates_and_caches_on_cache_miss(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_CACHE_TTL_SECONDS", 3600)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: False)
    monkeypatch.setattr(store, "cimd_get_cached", lambda url: None)
    monkeypatch.setattr(cimd, "_safe_fetch_json", lambda url: _valid_doc())

    put_calls = {}
    monkeypatch.setattr(
        store, "cimd_cache_put",
        lambda url, data, ttl_seconds: put_calls.update(url=url, data=data, ttl=ttl_seconds))

    client = cimd.fetch_client_metadata(_URL)
    assert client is not None
    assert client.client_id == _URL
    assert put_calls["url"] == _URL
    assert put_calls["ttl"] == 3600


def test_fetch_returns_none_and_does_not_cache_when_fetch_fails(monkeypatch):
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: False)
    monkeypatch.setattr(store, "cimd_get_cached", lambda url: None)
    monkeypatch.setattr(cimd, "_safe_fetch_json", lambda url: None)
    monkeypatch.setattr(
        store, "cimd_cache_put",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not cache a failed fetch")))

    assert cimd.fetch_client_metadata(_URL) is None


def test_fetch_returns_none_and_does_not_cache_when_document_invalid(monkeypatch):
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: False)
    monkeypatch.setattr(store, "cimd_get_cached", lambda url: None)
    # a lekért dokumentum client_id-je nem egyezik az URL-lel -> önigazolás sérül
    monkeypatch.setattr(
        cimd, "_safe_fetch_json",
        lambda url: _valid_doc(client_id="https://attacker.example/other.json"))
    monkeypatch.setattr(
        store, "cimd_cache_put",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not cache an invalid doc")))

    assert cimd.fetch_client_metadata(_URL) is None


# --------------------------------------------------------------------------- #
# admin denylist wiring
# --------------------------------------------------------------------------- #

def test_fetch_refetches_on_corrupt_cache_entry(monkeypatch):
    """Egy sérült/váratlan-alakú cache-bejegyzés sosem crashelhet a hívó OAuth-flow-nak —
    cache-missként kezelve friss fetch-csel kell folytatódnia (2. fázisú audit-találat)."""
    monkeypatch.setattr(dcr, "get_supported_scopes", lambda: ["task.read"])
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_ENABLED", True)
    monkeypatch.setattr(cimd.config, "OAUTH_CIMD_CACHE_TTL_SECONDS", 3600)
    monkeypatch.setattr(store, "cimd_is_denied", lambda url: False)
    monkeypatch.setattr(store, "cimd_get_cached", lambda url: {"unexpected": "shape"})
    monkeypatch.setattr(cimd, "_safe_fetch_json", lambda url: _valid_doc())
    monkeypatch.setattr(store, "cimd_cache_put", lambda *a, **k: None)

    client = cimd.fetch_client_metadata(_URL)
    assert client is not None
    assert client.client_id == _URL


def test_deny_and_undeny_delegate_to_store(monkeypatch):
    calls = []
    monkeypatch.setattr(store, "cimd_deny", lambda url: calls.append(("deny", url)))
    monkeypatch.setattr(store, "cimd_undeny", lambda url: calls.append(("undeny", url)))
    monkeypatch.setattr(cimd, "_revoke_issued_tokens", lambda url: None)

    cimd.deny(_URL)
    cimd.undeny(_URL)

    assert calls == [("deny", _URL), ("undeny", _URL)]


# --------------------------------------------------------------------------- #
# deny() -> már kiadott access/refresh tokenek kaszkádoló visszavonása
# (3. fázis, FK-probléma megoldása után)
# --------------------------------------------------------------------------- #

class _Query:
    def __init__(self, rows):
        self._rows = rows
        self.updated = False

    def filter(self, *a, **k):
        return self

    def update(self, values, synchronize_session=False):
        self.updated = True
        for r in self._rows:
            for k, v in values.items():
                setattr(r, k, v)
        return len(self._rows)


class _Session:
    def __init__(self, access_rows, refresh_rows):
        self._access_query = _Query(access_rows)
        self._refresh_query = _Query(refresh_rows)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def query(self, model):
        name = getattr(model, "__name__", "")
        return self._access_query if "AccessToken" in name else self._refresh_query

    def commit(self):
        pass


def test_deny_revokes_issued_access_and_refresh_tokens(monkeypatch):
    access_row = type("Row", (), {"revoked": False})()
    refresh_row = type("Row", (), {"revoked": False})()
    session = _Session([access_row], [refresh_row])
    monkeypatch.setattr(cimd, "SessionLocal", lambda: session)
    monkeypatch.setattr(store, "cimd_deny", lambda url: None)

    cimd.deny(_URL)

    assert access_row.revoked is True
    assert refresh_row.revoked is True
    assert session._access_query.updated is True
    assert session._refresh_query.updated is True
