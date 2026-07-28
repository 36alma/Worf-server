"""Unit tests for services.mcp.read_tools (mocked identity/DB/service layer)."""
import importlib
from uuid import UUID

from conftest import _prepare_env

_prepare_env()

read_tools = importlib.import_module("services.mcp.read_tools")
mcp_auth = importlib.import_module("services.mcp.auth")
group_id_module = importlib.import_module("services.group.utils.get.group_id")

_USER_ID = UUID("11111111-1111-1111-1111-111111111111")
_GROUP_ID = UUID("22222222-2222-2222-2222-222222222222")
_IDENTITY = mcp_auth.MCPIdentity(user_id=_USER_ID, ip="1.2.3.4")


def _patch_identity(monkeypatch):
    monkeypatch.setattr(read_tools, "require_mcp_identity", lambda: _IDENTITY)


def test_list_my_groups_impl_returns_encoded_groups(monkeypatch):
    _patch_identity(monkeypatch)
    monkeypatch.setattr(
        read_tools, "GetGroupMemberAllGroupFromUserID", lambda **kwargs: [_GROUP_ID],
    )
    monkeypatch.setattr(read_tools, "GetGroupName", lambda **kwargs: "Team")
    monkeypatch.setattr(read_tools, "GetGroupDescription", lambda **kwargs: "desc")
    monkeypatch.setattr(read_tools, "GetGroupMemberLenFromGroupID", lambda **kwargs: 3)

    groups = read_tools.list_my_groups_impl()

    assert len(groups) == 1
    assert groups[0]["name"] == "Team"
    assert groups[0]["description"] == "desc"
    assert groups[0]["member_number"] == 3
    # id must be the opaque encrypted form, round-trippable back to the UUID
    assert group_id_module.GroupID().decode(groups[0]["id"]) == _GROUP_ID


def test_list_my_groups_impl_skips_groups_with_no_name(monkeypatch):
    _patch_identity(monkeypatch)
    monkeypatch.setattr(
        read_tools, "GetGroupMemberAllGroupFromUserID", lambda **kwargs: [_GROUP_ID],
    )
    monkeypatch.setattr(read_tools, "GetGroupName", lambda **kwargs: None)

    groups = read_tools.list_my_groups_impl()

    assert groups == []


def test_get_group_impl_enforces_membership_before_returning_data(monkeypatch):
    _patch_identity(monkeypatch)
    encoded = group_id_module.GroupID().encode(_GROUP_ID)
    calls = {}

    def _ensure_group_member(**kwargs):
        calls["called_with"] = kwargs

    monkeypatch.setattr(read_tools, "ensure_group_member", _ensure_group_member)
    monkeypatch.setattr(read_tools, "GetGroupName", lambda **kwargs: "Team")
    monkeypatch.setattr(read_tools, "GetGroupDescription", lambda **kwargs: "desc")
    monkeypatch.setattr(read_tools, "GetGroupMemberLenFromGroupID", lambda **kwargs: 5)

    result = read_tools.get_group_impl(encoded)

    assert calls["called_with"]["group_id"] == _GROUP_ID
    assert calls["called_with"]["user_id"] == _USER_ID
    assert result == {
        "group_id": encoded,
        "group_name": "Team",
        "description": "desc",
        "member_number": 5,
    }


def test_list_group_posts_impl_uses_group_scope(monkeypatch):
    _patch_identity(monkeypatch)
    encoded = group_id_module.GroupID().encode(_GROUP_ID)
    monkeypatch.setattr(read_tools, "ensure_group_read_access", lambda **kwargs: None)

    captured = {}

    class _FakePostServices:
        @staticmethod
        def GetPostPanel(**kwargs):
            captured.update(kwargs)
            return {"posts": [], "total_posts": 0, "total_pages": 0, "current_page": 1}

    monkeypatch.setattr(read_tools, "PostServices", _FakePostServices)

    result = read_tools.list_group_posts_impl(encoded, 1, 20)

    assert captured["scope"] == "group"
    assert captured["requester_group_id"] == _GROUP_ID
    assert captured["user_id"] == _USER_ID
    assert result["total_pages"] == 0


def test_list_global_posts_impl_uses_global_scope(monkeypatch):
    _patch_identity(monkeypatch)
    monkeypatch.setattr(read_tools, "ensure_global_post_read_access", lambda **kwargs: None)

    captured = {}

    class _FakePostServices:
        @staticmethod
        def GetPostPanel(**kwargs):
            captured.update(kwargs)
            return {"posts": [], "total_posts": 0, "total_pages": 0, "current_page": 1}

    monkeypatch.setattr(read_tools, "PostServices", _FakePostServices)

    result = read_tools.list_global_posts_impl(1, 20)

    assert captured["scope"] == "global"
    assert "requester_group_id" not in captured
    assert result["total_pages"] == 0
