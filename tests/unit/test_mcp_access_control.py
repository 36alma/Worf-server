"""Unit tests for services.mcp.access_control (mocked DB)."""
import importlib
from uuid import UUID

import pytest

from conftest import _prepare_env

_prepare_env()

ac = importlib.import_module("services.mcp.access_control")

_GROUP_ID = UUID("22222222-2222-2222-2222-222222222222")
_USER_ID = UUID("11111111-1111-1111-1111-111111111111")
_ROLE_ID = UUID("33333333-3333-3333-3333-333333333333")


class _MemberRow:
    def __init__(self, group_role_id):
        self.group_role_id = group_role_id


class _Query:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *a, **k):
        return self

    def join(self, *a, **k):
        return self

    def first(self):
        return self._rows[0] if self._rows else None


class _Session:
    def __init__(self, rows):
        self._rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def begin(self):
        return self

    def query(self, *a, **k):
        return _Query(self._rows)


def test_ensure_group_member_passes_when_member(monkeypatch):
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([_MemberRow(None)]))
    ac.ensure_group_member(ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID)


def test_ensure_group_member_raises_when_not_member(monkeypatch):
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([]))
    with pytest.raises(Exception):
        ac.ensure_group_member(ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID)


def test_ensure_group_read_access_raises_when_not_member(monkeypatch):
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([]))
    with pytest.raises(Exception):
        ac.ensure_group_read_access(
            ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID, permission="group.post.read",
        )


def test_ensure_group_read_access_passes_when_role_has_permission(monkeypatch):
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([_MemberRow(_ROLE_ID)]))
    monkeypatch.setattr(ac, "RoleAndPermissionIsLinked", lambda **kwargs: True)
    ac.ensure_group_read_access(
        ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID, permission="group.post.read",
    )


def test_ensure_group_read_access_raises_when_role_lacks_permission(monkeypatch):
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([_MemberRow(_ROLE_ID)]))
    monkeypatch.setattr(ac, "RoleAndPermissionIsLinked", lambda **kwargs: False)
    with pytest.raises(Exception):
        ac.ensure_group_read_access(
            ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID, permission="group.post.read",
        )


def test_ensure_group_read_access_raises_when_member_has_no_role(monkeypatch):
    # group_role_id is None (member with no role assigned) -> RoleAndPermissionIsLinked
    # itself would return None for this input; treat "not True" as denied.
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([_MemberRow(None)]))
    monkeypatch.setattr(ac, "RoleAndPermissionIsLinked", lambda **kwargs: None)
    with pytest.raises(Exception):
        ac.ensure_group_read_access(
            ip="1.2.3.4", group_id=_GROUP_ID, user_id=_USER_ID, permission="group.post.read",
        )


def test_ensure_global_post_read_access_passes_when_linked(monkeypatch):
    monkeypatch.setattr(ac, "GetUserRoleID", lambda **kwargs: _ROLE_ID)
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([object()]))
    ac.ensure_global_post_read_access(ip="1.2.3.4", user_id=_USER_ID, permission="post.get.global")


def test_ensure_global_post_read_access_raises_when_not_linked(monkeypatch):
    monkeypatch.setattr(ac, "GetUserRoleID", lambda **kwargs: _ROLE_ID)
    monkeypatch.setattr(ac, "SessionLocal", lambda: _Session([]))
    with pytest.raises(Exception):
        ac.ensure_global_post_read_access(
            ip="1.2.3.4", user_id=_USER_ID, permission="post.get.global",
        )


# --- ensure_scope: OAuth 2.1 scope-enforcement for MCP tool calls ---

def _identity(scopes=frozenset(), enforce_scope=False):
    mcp_auth = importlib.import_module("services.mcp.auth")
    return mcp_auth.MCPIdentity(
        user_id=_USER_ID, ip="1.2.3.4", scopes=frozenset(scopes), enforce_scope=enforce_scope)


def test_ensure_scope_passes_for_native_token_regardless_of_scopes():
    ac.ensure_scope(_identity(scopes=frozenset(), enforce_scope=False), "group.post.read")


def test_ensure_scope_passes_when_oauth_token_covers_permission():
    ac.ensure_scope(
        _identity(scopes={"group.post.read"}, enforce_scope=True), "group.post.read")


def test_ensure_scope_raises_when_oauth_token_missing_permission():
    with pytest.raises(Exception):
        ac.ensure_scope(
            _identity(scopes={"post.get.global"}, enforce_scope=True), "group.post.read")
