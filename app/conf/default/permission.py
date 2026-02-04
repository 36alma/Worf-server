from typing import TypedDict, cast
from uuid import UUID

from services.permissions.utils.create import CreatePermission
from services.permissions.utils.checkpermissionexits import CheckPermissionExits
from core import logger


class PermissionSeed(TypedDict):
    name: str
    description: str
    tag: UUID | None


class DefaultPermissionConfig():
    def __init__(self) -> None:
        logger.info(False,e="Default Permission config init")
        global permissions
        permissions: list[PermissionSeed] = [
            {
                "name": "group.create",
                "description": "Group creation permission",
                "tag": None,
            }
        ]
    def upgrade(self):
        logger.info(False,e="Default Permission config upgrading")
        for permission in permissions:
            name = permission["name"]
            description = permission["description"]
            tag = permission.get("tag")
            if name and description:
                exists = cast(bool, CheckPermissionExits(False, permission_name=name))
                if not exists:
                    CreatePermission(False, name, description, tag)
                else:
                    logger.info(False,e="Default permission already exists: group.create")
        logger.info(False,e="Default Permission config upgrading completed")
