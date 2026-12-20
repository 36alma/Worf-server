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
            message="A felhasználó nem tagja a csoportnak.",
            extra={"group_id": str(group_id), "user_id": str(user_id)},
        )
    return list_commands(permissions)
