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


def _rp(perm="task.read"):
    return RequiredPermissions(perm)


def _extract(rp, payload):
    # név-manglingelt privát metódusok elérése
    rp._RequiredPermissions__extract_scopes(payload)


def _check_scope(rp):
    return rp._RequiredPermissions__check_scope()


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
