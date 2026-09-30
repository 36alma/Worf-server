"""Band 4 — RequiredPermissions OAuth scope-enforcement egységtesztek.

A scope-döntés magját (`__extract_scopes` + `__check_scope`) közvetlenül teszteljük:
- OAuth-token (van `client_id`) csak a benne engedélyezett scope-okra jogosít,
- natív first-party token (nincs `client_id`) marad tisztán role-alapú.
"""
import importlib

from conftest import _prepare_env

_prepare_env()

permissions = importlib.import_module("services.permissions.permissions")
RequiredPermissions = permissions.RequiredPermissions


class _Probe:
    """A dekorátor és a kérésenkénti kontextusa együtt (a scope-állapot a kontextusban él)."""

    def __init__(self, perm):
        self.decorator = RequiredPermissions(perm)
        self.ctx = permissions._PermissionContext()

    @property
    def enforce_scope(self):
        return self.ctx.enforce_scope

    @property
    def token_scopes(self):
        return self.ctx.token_scopes


def _rp(perm="task.read"):
    return _Probe(perm)


def _extract(rp, payload):
    # név-manglingelt privát metódusok elérése
    rp.decorator._RequiredPermissions__extract_scopes(rp.ctx, payload)


def _check_scope(rp):
    return rp.decorator._RequiredPermissions__check_scope(rp.ctx)


def test_native_token_no_client_id_is_role_only():
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "user_id": "u1"})
    assert rp.enforce_scope is False
    assert rp.token_scopes == set()
    # scope-gate átenged (a role-check dönt)
    assert _check_scope(rp) is True


def test_oauth_token_with_covering_scope_allowed():
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "client_id": "cid", "scope": "task.read group.create"})
    assert rp.enforce_scope is True
    assert rp.token_scopes == {"task.read", "group.create"}
    assert _check_scope(rp) is True


def test_oauth_token_missing_required_scope_denied():
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "client_id": "cid", "scope": "group.create"})
    assert rp.enforce_scope is True
    assert _check_scope(rp) is False


def test_oauth_token_empty_scope_denies_everything():
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "client_id": "cid", "scope": ""})
    assert rp.enforce_scope is True
    assert rp.token_scopes == set()
    assert _check_scope(rp) is False


def test_oauth_token_without_scope_claim_denies():
    # client_id jelen van (OAuth-token), de nincs scope claim -> üres scope -> tilt
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "client_id": "cid"})
    assert rp.enforce_scope is True
    assert rp.token_scopes == set()
    assert _check_scope(rp) is False


def test_non_string_scope_claim_treated_as_empty():
    rp = _rp("task.read")
    _extract(rp, {"sub": "u1", "client_id": "cid", "scope": ["task.read"]})
    # a scope claim nem string -> üres halmaz (defenzív)
    assert rp.token_scopes == set()
    assert _check_scope(rp) is False
