"""services.oauth.client_validation.load_client — hibrid dispatch (Fázis 3):
UUID -> a meglévő DB-lookup, https URL -> services.oauth.cimd.fetch_client_metadata.
"""
import importlib
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

client_validation = importlib.import_module("services.oauth.client_validation")
cimd = importlib.import_module("services.oauth.cimd")

_CIMD_URL = "https://client.example/oauth-client.json"


def _sentinel_client():
    return client_validation.LoadedClient(
        db_id=UUID("66666666-6666-6666-6666-666666666666"),
        client_id=_CIMD_URL, name="CIMD Client", secret_hash=None,
        redirect_uris=["https://cb.example/callback"],
        grant_types=["authorization_code"], scopes=[],
        token_endpoint_auth_method="none", is_public=True,
    )


def test_load_client_routes_url_shaped_id_to_cimd(monkeypatch):
    monkeypatch.setattr(cimd, "fetch_client_metadata", lambda url: _sentinel_client())
    monkeypatch.setattr(
        client_validation, "_load_registered_client",
        lambda cid: (_ for _ in ()).throw(AssertionError("must not hit the DB path")))

    client = client_validation.load_client(_CIMD_URL)
    assert client is not None
    assert client.client_id == _CIMD_URL


def test_load_client_routes_uuid_shaped_id_to_db_lookup(monkeypatch):
    monkeypatch.setattr(
        cimd, "fetch_client_metadata",
        lambda url: (_ for _ in ()).throw(AssertionError("must not hit the CIMD path")))
    called = {}

    def _fake_load_registered(cid):
        called["cid"] = cid
        return None

    monkeypatch.setattr(client_validation, "_load_registered_client", _fake_load_registered)

    result = client_validation.load_client("22222222-2222-2222-2222-222222222222")
    assert result is None
    assert called["cid"] == "22222222-2222-2222-2222-222222222222"


def test_load_client_returns_none_when_cimd_fetch_fails(monkeypatch):
    monkeypatch.setattr(cimd, "fetch_client_metadata", lambda url: None)
    assert client_validation.load_client(_CIMD_URL) is None
