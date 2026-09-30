"""A jegyzőkönyv archiválás/kuka/címke MCP tool-ok és a jogosultság-seed unit tesztjei (mockolt identity/service)."""
import importlib
import uuid
from types import SimpleNamespace

import pytest

from conftest import _prepare_env

_prepare_env()

minutes_tools = importlib.import_module("services.mcp.minutes_tools")
group_permission_module = importlib.import_module("conf.default.group_permission")
group_link_module = importlib.import_module("conf.default.group_link")
group_id_module = importlib.import_module("services.group.utils.get.group_id")
cover_module = importlib.import_module("services.minutes.utils.get.cover")

_USER_ID = uuid.uuid4()
_GROUP_UUID = uuid.uuid4()
_MINUTES_UUID = uuid.uuid4()
_GROUP_ID = group_id_module.GroupID().encode(_GROUP_UUID)
_MINUTES_ID = cover_module.MeetingMinutesIDCorver().encode(_MINUTES_UUID)


@pytest.fixture()
def calls(monkeypatch):
    """A `ensure_*` hívások és a service hívások rögzítése."""
    recorded = SimpleNamespace(read_access=[], scopes=[], service=[])
    monkeypatch.setattr(
        minutes_tools, "require_mcp_identity", lambda: SimpleNamespace(ip="1.2.3.4", user_id=_USER_ID))
    monkeypatch.setattr(
        minutes_tools, "ensure_group_read_access",
        lambda ip, group_id, user_id, permission: recorded.read_access.append(permission))
    monkeypatch.setattr(minutes_tools, "ensure_scope", lambda identity, permission: recorded.scopes.append(permission))

    def _fake_service(name, result):
        def _call(**kwargs):
            recorded.service.append((name, kwargs))
            return result
        return _call

    service = minutes_tools._minutes_service
    for name, result in (
        ("archive", True), ("unarchive", True), ("restore_deleted", True), ("delete", True),
        ("add_tags", ["a"]), ("remove_tags", []), ("list_tags", [{"name": "a", "count": 1}]),
        ("list_trash", {"minutes": [], "total_minutes": 0, "total_pages": 0, "current_page": 1}),
        ("list_minutes", {"minutes": [], "total_minutes": 0, "total_pages": 0, "current_page": 1}),
    ):
        monkeypatch.setattr(service, name, _fake_service(name, result))
    return recorded


@pytest.mark.parametrize("call, permission, expected", [
    (lambda: minutes_tools.archive_minutes_impl(_GROUP_ID, _MINUTES_ID), "group.minutes.archive",
     {"minutes_id": _MINUTES_ID, "archived": True}),
    (lambda: minutes_tools.unarchive_minutes_impl(_GROUP_ID, _MINUTES_ID), "group.minutes.archive",
     {"minutes_id": _MINUTES_ID, "unarchived": True}),
    (lambda: minutes_tools.restore_deleted_minutes_impl(_GROUP_ID, _MINUTES_ID), "group.minutes.delete",
     {"minutes_id": _MINUTES_ID, "restored": True}),
    (lambda: minutes_tools.delete_minutes_impl(_GROUP_ID, _MINUTES_ID), "group.minutes.delete",
     {"minutes_id": _MINUTES_ID, "deleted": True}),
    (lambda: minutes_tools.add_minutes_tags_impl(_GROUP_ID, _MINUTES_ID, ["a"]), "group.minutes.modify",
     {"minutes_id": _MINUTES_ID, "tags": ["a"]}),
    (lambda: minutes_tools.remove_minutes_tags_impl(_GROUP_ID, _MINUTES_ID, ["a"]), "group.minutes.modify",
     {"minutes_id": _MINUTES_ID, "tags": []}),
    (lambda: minutes_tools.list_minutes_tags_impl(_GROUP_ID), "group.minutes.read",
     {"tags": [{"name": "a", "count": 1}]}),
])
def test_mcp_tools_check_the_same_permission_as_the_rest_route(calls, call, permission, expected):
    assert call() == expected
    # a REST route-tal azonos jog: mind a szerepkör-ellenőrzés, mind az OAuth scope ugyanezt kéri
    assert calls.read_access == [permission]
    assert calls.scopes == [permission]


def test_list_minutes_trash_requires_delete_permission_and_encodes_ids(calls):
    result = minutes_tools.list_minutes_trash_impl(_GROUP_ID, page_number=2, load_number=5)

    assert result["total_minutes"] == 0
    assert calls.read_access == ["group.minutes.delete"] and calls.scopes == ["group.minutes.delete"]
    assert calls.service == [
        ("list_trash", {"ip": "1.2.3.4", "group_id": _GROUP_UUID, "page_number": 2, "load_number": 5})]


def test_list_minutes_impl_passes_tag_and_archived_filters(calls):
    minutes_tools.list_minutes_impl(_GROUP_ID, tag="Pénzügy", archived=None)

    _, kwargs = calls.service[0]
    assert kwargs["tag"] == "Pénzügy" and kwargs["archived"] is None
    assert calls.read_access == ["group.minutes.read"]


def test_mcp_archive_tool_decodes_ids_and_acts_as_the_caller(calls):
    minutes_tools.archive_minutes_impl(_GROUP_ID, _MINUTES_ID)

    assert calls.service == [("archive", {
        "ip": "1.2.3.4", "minutes_id": _MINUTES_UUID, "group_id": _GROUP_UUID, "actor_user_id": _USER_ID})]


def test_archive_permission_is_seeded_and_linked_to_leader():
    seeded = {seed.permission_name for seed in group_permission_module.DefaultGroupPermission("127.0.0.1").link}
    linked = {
        (seed.role_name, seed.permission_name)
        for seed in group_link_module.DefaultGroupLinkPermission("127.0.0.1").link
    }

    assert "group.minutes.archive" in seeded
    assert ("Leader", "group.minutes.archive") in linked
