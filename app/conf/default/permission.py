from uuid import UUID
from services.permissions.utils.create import CreatePermission
from services.permissions.utils.checkpermissionexits import CheckPermissionExits
from core import logger
from typing import cast

class PermissionSeed():
    def __init__(self,name:str,description:str,tag:UUID|None=None) -> None:
        self.name = name
        self.description = description
        self.tag = tag


class DefaultPermissionConfig():
    def __init__(self) -> None:
        logger.info(False,e="Alapértelmezett jogosultság konfiguráció inicializálva.")
        self.permissions: list[PermissionSeed] = [
            PermissionSeed(name="group.get.user",description="User get members groups"),
            PermissionSeed(name="group.get.all.group",description="User get all groups."),
            PermissionSeed(name="group.create",description="Group creation permission"),
            PermissionSeed(name="group.delete.group",description="Group delete permission"),
            PermissionSeed(name="group.modify.base",description="Group base data modify permission"),
            PermissionSeed(name="group.delete.remove.userfromgroup",description="Group remove user from group"),
            PermissionSeed(name="user.get.prealluser",description="Get all user some parameters"),
            PermissionSeed(name="group.create.add.usertogroup",description="Add user to group"),
            PermissionSeed(name="global.calendar.event.create",description="Create global group calendar event"),
            PermissionSeed(name="global.calendar.event.modify",description="Modify event as global"),
            PermissionSeed(name="global.calendar.event.delete",description="Delete global group calendar event"),
            PermissionSeed(name="user.post.edit.admin.userprofil",description="Admin panel edit user data"),
            PermissionSeed(name="role.get.all.role",description="Get all role."),
            PermissionSeed(name="user.get.edit.admin.userprofil",description="Get user data in admin panel."),
            PermissionSeed(name="user.post.post.userprofil",description="Edit user"),
            PermissionSeed(name="post.create.global",description="Globalis bejegyzes letrehozasa"),
            PermissionSeed(name="post.get.global",description="Globalis bejegyzes(ek) lekerdezese"),
            PermissionSeed(name="post.delete.global",description="Globalis bejegyzes torlese"),
            PermissionSeed(name="post.delete.other.global",description="Mas felhasznalo globalis bejegyzesenek torlese",),
            
            ]
    def upgrade(self):
        logger.info(False,e="Alapértelmezett jogosultság konfiguráció frissítése")
        for permission in self.permissions:
            name = permission.name
            description = permission.description
            tag = permission.tag
            if name and description:
                exists = cast(bool, CheckPermissionExits(False, permission_name=name))
                if not exists:
                    CreatePermission(False, name, description, tag)
                else:
                    logger.info(False,e=f"Az alapértelmezett jogosultság már létezik: {name}")
        logger.info(False,e="Alapértelmezett jogosultság konfiguráció frissítése kész")
