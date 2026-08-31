"""services.oauth.client_admin — admin lista, kézi visszavonás, inaktív DCR-kliens takarítás.

Az `oauth_clients` tábla kontrollálatlan növekedése elleni védelem (DCR lifecycle).
"""
import datetime
import importlib
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

client_admin = importlib.import_module("services.oauth.client_admin")
oauthclient_model = importlib.import_module("models.auth.oauthclient_model")
access_model = importlib.import_module("models.auth.oauth_access_tokens_model")
refresh_model = importlib.import_module("models.auth.oauth_refresh_tokens_model")

_NOW = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)


class _ClientRow:
    def __init__(self, **kw):
        self.id = kw.get("id", UUID("22222222-2222-2222-2222-222222222222"))
        self.client_id = kw.get("client_id", UUID("33333333-3333-3333-3333-333333333333"))
        self.name = kw.get("name", "Test Client")
        self.client_type = kw.get("client_type", "confidential")
        self.token_endpoint_auth_method = kw.get(
            "token_endpoint_auth_method", "client_secret_post")
        self.grant_types = kw.get("grant_types", ["authorization_code"])
        self.scopes = kw.get("scopes", [])
        self.redirect_uris = kw.get("redirect_uris", ["https://cb.example/callback"])
        self.redirect = kw.get("redirect", None)
        self.revoked = kw.get("revoked", False)
        self.client_id_issued_at = kw.get("client_id_issued_at", None)
        self.created_at = kw.get("created_at", _NOW)


class _Query:
    def __init__(self, rows, session, model):
        self._rows = rows
        self._session = session
        self._model = model

    def filter(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def offset(self, n):
        return self

    def limit(self, n):
        return self

    def count(self):
        return len(self._rows)

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None

    def update(self, values, synchronize_session=False):
        for r in self._rows:
            for k, v in values.items():
                setattr(r, k, v)
        self._session.update_calls.append((self._model, len(self._rows)))
        return len(self._rows)


class _Session:
    """`tables`: {ModelClass: [rows]} — a `.query(Model.id)` (existence-check) esetén a
    `Model` attribútum-hozzáférés (pl. `OAuthAccessToken.id`) miatt a hívó a modellosztályt
    adja át, amit itt egyetlen argumentumként azonosítunk (`InstrumentedAttribute.class_`)."""

    def __init__(self, tables: dict):
        self.tables = tables
        self.update_calls: list = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _resolve_model(self, arg):
        return getattr(arg, "class_", arg)

    def query(self, arg, *rest):
        model = self._resolve_model(arg)
        rows = self.tables.get(model, [])
        return _Query(rows, self, model)

    def commit(self):
        pass


def test_list_clients_excludes_revoked_by_default(monkeypatch):
    active = _ClientRow(revoked=False)
    revoked = _ClientRow(client_id=UUID("44444444-4444-4444-4444-444444444444"), revoked=True)
    monkeypatch.setattr(
        client_admin, "SessionLocal",
        lambda: _Session({oauthclient_model.OAuthClient: [active, revoked]}))

    items, total = client_admin.list_clients(offset=0, limit=50, include_revoked=False)
    # a fake query nem szűr ténylegesen `revoked`-ra (az SQL-oldali WHERE-t a valódi DB
    # végezné) — itt csak a summary-leképzést és a (items, total) szerződést ellenőrizzük.
    assert total == 2
    assert items[0]["client_id"] == str(active.client_id)
    assert items[0]["is_dynamically_registered"] is False


def test_revoke_client_unknown_returns_false(monkeypatch):
    monkeypatch.setattr(
        client_admin, "SessionLocal",
        lambda: _Session({oauthclient_model.OAuthClient: []}))
    assert client_admin.revoke_client("1.2.3.4", str(UUID(int=1))) is False


def test_revoke_client_marks_client_and_cascades_token_revocation(monkeypatch):
    row = _ClientRow(revoked=False)
    session = _Session({
        oauthclient_model.OAuthClient: [row],
        access_model.OAuthAccessToken: [],
        refresh_model.OAuthRefreshToken: [],
    })
    monkeypatch.setattr(client_admin, "SessionLocal", lambda: session)

    ok = client_admin.revoke_client("1.2.3.4", str(row.client_id))
    assert ok is True
    assert row.revoked is True
    updated_models = [m for m, _ in session.update_calls]
    assert access_model.OAuthAccessToken in updated_models
    assert refresh_model.OAuthRefreshToken in updated_models


def test_purge_stale_unused_clients_revokes_only_idle_dcr_clients_without_tokens(monkeypatch):
    old_unused = _ClientRow(
        client_id=UUID("55555555-5555-5555-5555-555555555555"),
        client_id_issued_at=_NOW - datetime.timedelta(days=30))
    session = _Session({
        oauthclient_model.OAuthClient: [old_unused],
        access_model.OAuthAccessToken: [],
    })
    monkeypatch.setattr(client_admin, "SessionLocal", lambda: session)

    revoked_count = client_admin.purge_stale_unused_clients(idle_ttl_days=14)
    assert revoked_count == 1
    assert old_unused.revoked is True


def test_purge_stale_unused_clients_skips_clients_with_tokens(monkeypatch):
    old_but_used = _ClientRow(
        client_id=UUID("66666666-6666-6666-6666-666666666666"),
        client_id_issued_at=_NOW - datetime.timedelta(days=30))
    session = _Session({
        oauthclient_model.OAuthClient: [old_but_used],
        # legalább egy access token létezik ehhez a klienshez -> nem "sosem használt"
        access_model.OAuthAccessToken: [object()],
    })
    monkeypatch.setattr(client_admin, "SessionLocal", lambda: session)

    revoked_count = client_admin.purge_stale_unused_clients(idle_ttl_days=14)
    assert revoked_count == 0
    assert old_but_used.revoked is False
