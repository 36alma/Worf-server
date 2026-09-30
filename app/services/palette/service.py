from typing import Any
from uuid import UUID

from core import PermissionDeniedError
from services.palette.catalog import list_commands
from services.palette.permissions import GetMemberGroupPermissionNames


def list_commands_for_member(ip: str, group_id: UUID, user_id: UUID) -> list[dict[str, Any]]:
    """A `/` parancsmenü katalógusa a felhasználó jogosultságaival az adott
    csoportban. Nem csoporttagnak 403 (nem derül ki, létezik-e a csoport)."""
    permissions = GetMemberGroupPermissionNames(ip=ip, group_id=group_id, user_id=user_id)
    if permissions is None:
        raise PermissionDeniedError(
            ip=ip,
            message=f"A felhasználó nem tagja a csoportnak. (GROUP_ID:{group_id} USER_ID:{user_id})",
        )
    return list_commands(permissions)
