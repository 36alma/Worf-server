"""Egységteszt a közös family-revocation modulhoz (mockolt DB)."""
import importlib
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

fr = importlib.import_module("services.auth.token.refresh.family_revocation")
refresh_model = importlib.import_module("models.auth.oauth_refresh_tokens_model")
access_model = importlib.import_module("models.auth.oauth_access_tokens_model")

_FAMILY = UUID("33333333-3333-3333-3333-333333333333")
_USER = UUID("44444444-4444-4444-4444-444444444444")


class _Row:
    def __init__(self, access_token_id, revoked=False):
        self.access_token_id = access_token_id
        self.revoked = revoked
        self.rotated_at = None


class _Query:
    def __init__(self, rows, capture, is_refresh):
        self._rows = rows
        self._capture = capture
        self._is_refresh = is_refresh

    def filter(self, *a, **k):
        return self

    def with_for_update(self):
        return self

    def all(self):
        return self._rows

    def update(self, values, synchronize_session=False):
        self._capture["access_update_called"] = True
        return len(self._rows)


class _Session:
    def __init__(self, rows, capture):
        self._rows = rows
        self._capture = capture

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def query(self, model):
        is_refresh = model is refresh_model.OAuthRefreshToken
        return _Query(self._rows if is_refresh else [], self._capture, is_refresh)

    def commit(self):
        pass


def test_revoke_family_revokes_all_rows_and_logs(monkeypatch):
    rows = [_Row(UUID("55555555-5555-5555-5555-555555555555")),
            _Row(UUID("66666666-6666-6666-6666-666666666666"))]
    capture = {}
    monkeypatch.setattr(fr, "SessionLocal", lambda: _Session(rows, capture))
    logged = {}
    monkeypatch.setattr(fr, "log_reuse_security_event",
                        lambda ip, uid: logged.update(ip=ip, uid=uid))

    fr.revoke_family("1.2.3.4", _FAMILY, _USER, "trigger-hash")

    assert all(r.revoked for r in rows), "minden family-sor visszavonva"
    assert capture.get("access_update_called") is True, "access tokenek bulk-revoke"
    assert logged == {"ip": "1.2.3.4", "uid": _USER}, "security-log meghívva"
