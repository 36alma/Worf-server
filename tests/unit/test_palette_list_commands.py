"""`/` parancs-katalógus unit tesztjei (fix, MCP-független, jogosultságra szűrt lista)."""
from conftest import _prepare_env

_prepare_env()

from services.palette import catalog  # noqa: E402
from services.palette.catalog import COMMANDS, REFERENCE_TYPES, list_commands  # noqa: E402

ALL_PERMISSIONS = frozenset(
    action.permission for command in COMMANDS for action in command.actions
)


def _by_name(permissions):
    return {cmd["name"]: cmd for cmd in list_commands(permissions)}


def _actions(cmd):
    return [a["action"] for a in cmd["actions"]]


def test_full_permissions_give_every_command_with_every_action():
    commands = _by_name(ALL_PERMISSIONS)
    assert set(commands) == {"task", "event", "post", "minutes", "file"}
    for cmd in commands.values():
        assert _actions(cmd) == ["create", "modify", "delete", "reference"]


def test_no_permissions_give_empty_catalog():
    assert list_commands(frozenset()) == []


def test_only_task_create_permission_shows_only_task_create():
    commands = _by_name({"group.task.create"})
    assert set(commands) == {"task"}
    assert _actions(commands["task"]) == ["create"]


def test_read_only_permissions_show_only_reference():
    commands = _by_name({"group.task.read", "group.post.read", "group.minutes.read"})
    assert set(commands) == {"task", "post", "minutes"}
    for cmd in commands.values():
        assert _actions(cmd) == ["reference"]


def test_modify_and_delete_are_hidden_without_their_permission():
    commands = _by_name({"group.post.create", "group.post.read"})
    assert _actions(commands["post"]) == ["create", "reference"]


def test_event_write_permission_covers_create_modify_delete_but_not_reference():
    commands = _by_name({"group.calendar.event.write"})
    assert _actions(commands["event"]) == ["create", "modify", "delete"]
    commands = _by_name({"group.calendar.event.read"})
    assert _actions(commands["event"]) == ["reference"]


def test_file_actions_follow_upload_and_read_permissions():
    assert _actions(_by_name({"group.file.upload"})["file"]) == ["create", "modify", "delete"]
    assert _actions(_by_name({"group.file.read"})["file"]) == ["reference"]


def test_permission_of_another_command_does_not_leak_actions():
    commands = _by_name({"group.task.delete"})
    assert set(commands) == {"task"}
    assert _actions(commands["task"]) == ["delete"]


def test_catalog_has_no_mcp_tool_names():
    names = {cmd["name"] for cmd in _by_name(ALL_PERMISSIONS).values()}
    assert names.isdisjoint({"create_task", "create_group", "health_check", "list_minutes"})


def test_catalog_shape_has_expected_keys_and_hides_permission_names():
    commands = list_commands(ALL_PERMISSIONS)
    assert commands
    for cmd in commands:
        assert set(cmd.keys()) == {"name", "title", "description", "actions"}
        assert cmd["actions"]
        for action in cmd["actions"]:
            assert set(action.keys()) == {"action", "title"}
            assert action["action"] in {"create", "modify", "delete", "reference"}


def test_reference_types_match_catalog():
    assert REFERENCE_TYPES == {"task", "event", "post", "minutes", "file"}


def test_palette_package_does_not_expose_mcp_gateway():
    import services.palette as palette

    assert not hasattr(palette, "invoke_command")
    assert not hasattr(catalog, "invoke_command")
