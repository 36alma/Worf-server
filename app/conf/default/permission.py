from uuid import UUID
from services.permissions.utils.create import CreatePermission
from services.permissions.utils.checkpermissionexits import CheckPermissionExits
from core import logger
from typing import cast


class PermissionSeed():
    def __init__(self, name: str, description: str, tag: UUID | None = None) -> None:
        self.name = name
        self.description = description
        self.tag = tag


class DefaultPermissionConfig():
    def __init__(self) -> None:
        logger.info(False, {}, "Alapértelmezett jogosultság konfiguráció inicializálva.")
        self.permissions: list[PermissionSeed] = [
            PermissionSeed(name="group.get.user", description="User get members groups"),
            PermissionSeed(name="group.get.all.group", description="User get all groups."),
            PermissionSeed(name="group.get.group", description="User get one group."),
            PermissionSeed(name="group.create", description="Group creation permission"),
            PermissionSeed(name="group.delete.group", description="Group delete permission"),
            PermissionSeed(name="group.modify.base",
                           description="Group base data modify permission"),
            PermissionSeed(
                name="group.delete.remove.userfromgroup",
                description="Group remove user from group"),
            PermissionSeed(name="user.get.prealluser", description="Get all user some parameters"),
            PermissionSeed(name="group.create.add.usertogroup", description="Add user to group"),
            PermissionSeed(name="group.get.users.admin.panel",
                           description="Admin panel get users from selected group"),
            PermissionSeed(
                name="group.get.users.notingroup.admin.panel",
                description="Admin panel get users who are not members of selected group with pagination"),
            PermissionSeed(name="group.admin.role.management",
                           description="Admin management for group roles and group permissions"),
            PermissionSeed(
                name="global.calendar.event.create",
                description="Create global group calendar event"),
            PermissionSeed(
                name="global.calendar.event.modify",
                description="Modify event as global"),
            PermissionSeed(
                name="global.calendar.event.delete",
                description="Delete global group calendar event"),
            PermissionSeed(
                name="user.post.edit.admin.userprofil",
                description="Admin panel edit user data"),
            PermissionSeed(
                name="user.post.create.admin.user",
                description="Admin panel create user"),
            PermissionSeed(name="role.get.all.role", description="Get all role."),
            PermissionSeed(
                name="user.get.edit.admin.userprofil",
                description="Get user data in admin panel."),
            PermissionSeed(name="user.post.post.userprofil", description="Edit user"),
            PermissionSeed(name="post.create.global", description="Globalis bejegyzes letrehozasa"),
            PermissionSeed(name="post.get.global",
                           description="Globalis bejegyzes(ek) lekerdezese"),
            PermissionSeed(name="post.modify.global", description="Globalis bejegyzes modositas"),
            PermissionSeed(name="post.delete.global", description="Globalis bejegyzes torlese"),
            PermissionSeed(name="post.modify.other.global",
                           description="Mas felhasznalo globalis bejegyzesenek modositas"),
            PermissionSeed(name="post.restore.global", description="Globalis bejegyzes visszaallitasa a kukabol"),
            PermissionSeed(name="post.purge.global", description="Globalis bejegyzes vegleges torlese a kukabol"),
            PermissionSeed(name="post.tag.manage.global", description="Globalis bejegyzes cimkek kezelese"),
            PermissionSeed(
                name="post.comment.create.global", description="Globalis bejegyzeshez hozzaszolas es reakcio"),
            PermissionSeed(
                name="post.comment.delete.other.global", description="Mas hozzaszolasanak torlese globalis bejegyzesnel"),
            PermissionSeed(name="post.review.global", description="Globalis bejegyzesek jovahagyasa es elutasitasa"),
            PermissionSeed(name="post.pin.global", description="Globalis bejegyzes kituzese"),
            PermissionSeed(
                name="post.delete.other.global",
                description="Mas felhasznalo globalis bejegyzesenek torlese",
            ),
            PermissionSeed(
                name="post.category.create.global",
                description="Globalis post kategoria letrehozasa"),
            PermissionSeed(name="post.category.get.global",
                           description="Globalis post kategoriak lekerdezese"),
            PermissionSeed(
                name="post.category.modify.global",
                description="Globalis post kategoria modositas"),
            PermissionSeed(
                name="post.category.delete.global",
                description="Globalis post kategoria torlese"),
            PermissionSeed(name="user.delete.user", description="User delete permission"),
            PermissionSeed(name="file.upload.global", description="Global file upload permission"),
            PermissionSeed(
                name="files.storage.limit.user.set",
                description="Set per-user storage limit (admin)"),
            PermissionSeed(
                name="files.storage.limit.group.set",
                description="Set per-group storage limit (admin)"),
            PermissionSeed(
                name="files.read",
                description="MCP scope: list files, read metadata and shares "
                            "(actual authorization is ownership/capability-based)"),
            PermissionSeed(
                name="files.write",
                description="MCP scope: delete files "
                            "(actual authorization is ownership/capability-based)"),
            PermissionSeed(
                name="files.share",
                description="MCP scope: create/revoke file shares "
                            "(actual authorization is ownership/capability-based)"),
            PermissionSeed(
                name="oauth.client.list.admin",
                description="Admin panel list OAuth clients (DCR lifecycle)"),
            PermissionSeed(
                name="oauth.client.revoke.admin",
                description="Admin panel revoke an OAuth client and its tokens"),
            PermissionSeed(
                name="oauth.cimd.deny.admin",
                description="Admin panel deny/undeny a CIMD client_id URL (Client ID Metadata Document)"),
            PermissionSeed(
                name="audit.read.own",
                description="Sajat audit esemenyek megtekintese"),
            PermissionSeed(
                name="security.account.manage",
                description="Fiok zarolasa es feloldasa"),
            PermissionSeed(
                name="security.ip.manage",
                description="IP-cim tiltasa es a tiltas feloldasa"),
            PermissionSeed(
                name="security.session.view",
                description="Mas felhasznalo munkameneteinek megtekintese"),
            PermissionSeed(
                name="security.session.revoke",
                description="Mas felhasznalo kileptetese"),
            PermissionSeed(
                name="security.mfa.disable",
                description="Mas felhasznalo 2FA-janak kikapcsolasa"),
            PermissionSeed(
                name="system.root.access",
                description="Root szint: ettol a root fiok es szerepkor kisebb jogosultsaggal nem modosithato"),
            PermissionSeed(
                name="notification.read",
                description="Sajat ertesitesi inbox es ertesitesi beallitasok olvasasa"),
            PermissionSeed(
                name="notification.modify",
                description="Sajat inbox-elemek olvasottra/archivaltra allitasa, torlese; ertesitesi kivetelek modositasa"),
            PermissionSeed(
                name="notification.action",
                description="Inbox-akcio vegrehajtasa (pl. esemenymeghivas elfogadasa); a domain-jogot kulon ellenorzi"),
        ]

    def upgrade(self):
        logger.info(False, {}, "Alapértelmezett jogosultság konfiguráció frissítése")
        for permission in self.permissions:
            name = permission.name
            description = permission.description
            tag = permission.tag
            if name and description:
                exists = cast(bool, CheckPermissionExits(False, permission_name=name))
                if not exists:
                    CreatePermission(False, name, description, tag)
                else:
                    logger.info(False, {"permission_name": name}, "Az alapértelmezett jogosultság már létezik.")
        logger.info(False, {}, "Alapértelmezett jogosultság konfiguráció frissítése kész")
