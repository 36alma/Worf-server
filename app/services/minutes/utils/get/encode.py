from typing import Any, cast
from uuid import UUID

from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.user.utils.get.user_id_corver import UserID

_MINUTES_ID_KEYS = {"id", "root_minutes_id", "minutes_id", "agenda_item_id"}
_USER_ID_KEYS = {
    "minute_taker_id", "presenter_id", "assignee_user_id", "uploaded_by_user_id", "user_id",
    "deleted_by_id", "archived_by_id",
}
_GROUP_ID_KEYS = {"group_id", "assignee_group_id"}

_minutes_id_cover = MeetingMinutesIDCorver()
_user_id_cover = UserID()
_group_id_cover = GroupID()
_file_id_cover = FileID()


def _encode_minutes_value(key: str, value: Any) -> Any:
    if not isinstance(value, UUID):
        return value
    if key in _MINUTES_ID_KEYS:
        return _minutes_id_cover.encode(value)
    if key == "file_id":
        return _file_id_cover.encode(value)
    if key in _USER_ID_KEYS:
        return _user_id_cover.encode(value)
    if key in _GROUP_ID_KEYS:
        return _group_id_cover.encode(value)
    if key == "calendar_event_id":
        return str(value)
    return value


def encode_minutes_node(key: str, value: Any) -> Any:
    """Egy dict/list/skaláris értéket kódol rekurzívan - közös logika a REST
    route (`api/v1/minutes_route.py`) és az MCP tool-ok (`services/mcp/minutes_tools.py`)
    között, mivel mindkettő ugyanazt a mélyen beágyazott `MeetingMinutesDetailSchema`-
    struktúrát adja vissza opaque-id-kódolással."""
    if isinstance(value, dict):
        return encode_minutes_payload(cast(dict[str, Any], value))
    if isinstance(value, list):
        value_list = cast(list[Any], value)  # type: ignore[redundant-cast]
        return [encode_minutes_node(key, item) for item in value_list]
    return _encode_minutes_value(key, value)


def encode_minutes_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: encode_minutes_node(key, value) for key, value in payload.items()}
