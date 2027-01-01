from services.role.link import RoleLink
from services.role.unlink import UnLinkRolePermission
from services.role.utils.checkrolepermissionexits import CheckRolePermissionExits
from core import logger


class LinkSeed():
    def __init__(self, role_name: str, permission_name: str) -> None:
        self.role_name = role_name
        self.permission_name = permission_name


class DefaultLinkRolePermissionConfig():
    def __init__(self):
        logger.info(
            False, {},
            "Alapértelmezett szerep-jogosultság összekapcsolás konfiguráció inicializálva.")
        self.link: list[LinkSeed] = [
            # root - teljes hozzaferes minden jogosultsaghoz
            LinkSeed(role_name="root", permission_name="audit.read.own"),
            LinkSeed(role_name="root", permission_name="group.create"),
            LinkSeed(role_name="root", permission_name="group.get.all.group"),
            LinkSeed(role_name="root", permission_name="group.get.group"),
            LinkSeed(role_name="root", permission_name="group.get.user"),
            LinkSeed(role_name="root", permission_name="group.delete.group"),
            LinkSeed(role_name="root", permission_name="system.root.access"),
            LinkSeed(role_name="root", permission_name="security.account.manage"),
            LinkSeed(role_name="root", permission_name="security.ip.manage"),
            LinkSeed(role_name="root", permission_name="security.session.view"),
            LinkSeed(role_name="root", permission_name="security.session.revoke"),
            LinkSeed(role_name="root", permission_name="security.mfa.disable"),
            LinkSeed(role_name="root", permission_name="group.modify.base"),
            LinkSeed(role_name="root", permission_name="group.delete.remove.userfromgroup"),
            LinkSeed(role_name="root", permission_name="user.get.prealluser"),
            LinkSeed(role_name="root", permission_name="group.create.add.usertogroup"),
            LinkSeed(role_name="root", permission_name="group.get.users.admin.panel"),
            LinkSeed(role_name="root", permission_name="group.get.users.notingroup.admin.panel"),
            LinkSeed(role_name="root", permission_name="group.admin.role.management"),
            LinkSeed(role_name="root", permission_name="global.calendar.event.create"),
            LinkSeed(role_name="root", permission_name="global.calendar.event.modify"),
            LinkSeed(role_name="root", permission_name="global.calendar.event.delete"),
            LinkSeed(role_name="root", permission_name="user.post.edit.admin.userprofil"),
            LinkSeed(role_name="root", permission_name="user.post.create.admin.user"),
            LinkSeed(role_name="root", permission_name="role.get.all.role"),
            LinkSeed(role_name="root", permission_name="user.get.edit.admin.userprofil"),
            LinkSeed(role_name="root", permission_name="user.post.post.userprofil"),
            LinkSeed(role_name="root", permission_name="post.create.global"),
            LinkSeed(role_name="root", permission_name="post.get.global"),
            LinkSeed(role_name="root", permission_name="post.modify.global"),
            LinkSeed(role_name="root", permission_name="post.delete.global"),
            LinkSeed(role_name="root", permission_name="post.modify.other.global"),
            LinkSeed(role_name="root", permission_name="post.delete.other.global"),
            LinkSeed(role_name="root", permission_name="post.pin.global"),
            LinkSeed(role_name="root", permission_name="post.review.global"),
            LinkSeed(role_name="root", permission_name="post.comment.create.global"),
            LinkSeed(role_name="root", permission_name="post.comment.delete.other.global"),
            LinkSeed(role_name="root", permission_name="post.tag.manage.global"),
            LinkSeed(role_name="root", permission_name="post.restore.global"),
            LinkSeed(role_name="root", permission_name="post.purge.global"),
            LinkSeed(role_name="root", permission_name="post.category.create.global"),
            LinkSeed(role_name="root", permission_name="post.category.get.global"),
            LinkSeed(role_name="root", permission_name="post.category.modify.global"),
            LinkSeed(role_name="root", permission_name="post.category.delete.global"),
            LinkSeed(role_name="root", permission_name="user.delete.user"),
            LinkSeed(role_name="root", permission_name="files.storage.limit.user.set"),
            LinkSeed(role_name="root", permission_name="files.storage.limit.group.set"),
            LinkSeed(role_name="root", permission_name="files.read"),
            LinkSeed(role_name="root", permission_name="files.write"),
            LinkSeed(role_name="root", permission_name="files.share"),
            LinkSeed(role_name="root", permission_name="oauth.client.list.admin"),
            LinkSeed(role_name="root", permission_name="oauth.client.revoke.admin"),
            LinkSeed(role_name="root", permission_name="oauth.cimd.deny.admin"),

            # admin - teljes admin panel hozzaferes, de nem rendszerszintu (root) muveletek
            LinkSeed(role_name="admin", permission_name="audit.read.own"),
            LinkSeed(role_name="admin", permission_name="security.account.manage"),
            LinkSeed(role_name="admin", permission_name="security.ip.manage"),
            LinkSeed(role_name="admin", permission_name="security.session.view"),
            LinkSeed(role_name="admin", permission_name="security.session.revoke"),
            LinkSeed(role_name="admin", permission_name="security.mfa.disable"),
            LinkSeed(role_name="admin", permission_name="group.get.all.group"),
            LinkSeed(role_name="admin", permission_name="group.get.group"),
            LinkSeed(role_name="admin", permission_name="group.get.user"),
            LinkSeed(role_name="admin", permission_name="group.create"),
            LinkSeed(role_name="admin", permission_name="group.delete.group"),
            LinkSeed(role_name="admin", permission_name="group.modify.base"),
            LinkSeed(role_name="admin", permission_name="group.delete.remove.userfromgroup"),
            LinkSeed(role_name="admin", permission_name="user.get.prealluser"),
            LinkSeed(role_name="admin", permission_name="group.create.add.usertogroup"),
            LinkSeed(role_name="admin", permission_name="group.get.users.admin.panel"),
            LinkSeed(role_name="admin", permission_name="group.get.users.notingroup.admin.panel"),
            LinkSeed(role_name="admin", permission_name="group.admin.role.management"),
            LinkSeed(role_name="admin", permission_name="global.calendar.event.create"),
            LinkSeed(role_name="admin", permission_name="global.calendar.event.modify"),
            LinkSeed(role_name="admin", permission_name="global.calendar.event.delete"),
            LinkSeed(role_name="admin", permission_name="user.post.edit.admin.userprofil"),
            LinkSeed(role_name="admin", permission_name="user.post.create.admin.user"),
            LinkSeed(role_name="admin", permission_name="role.get.all.role"),
            LinkSeed(role_name="admin", permission_name="user.get.edit.admin.userprofil"),
            LinkSeed(role_name="admin", permission_name="user.post.post.userprofil"),
            LinkSeed(role_name="admin", permission_name="post.create.global"),
            LinkSeed(role_name="admin", permission_name="post.get.global"),
            LinkSeed(role_name="admin", permission_name="post.modify.global"),
            LinkSeed(role_name="admin", permission_name="post.delete.global"),
            LinkSeed(role_name="admin", permission_name="post.modify.other.global"),
            LinkSeed(role_name="admin", permission_name="post.delete.other.global"),
            LinkSeed(role_name="admin", permission_name="post.pin.global"),
            LinkSeed(role_name="admin", permission_name="post.review.global"),
            LinkSeed(role_name="admin", permission_name="post.comment.create.global"),
            LinkSeed(role_name="admin", permission_name="post.comment.delete.other.global"),
            LinkSeed(role_name="admin", permission_name="post.tag.manage.global"),
            LinkSeed(role_name="admin", permission_name="post.restore.global"),
            LinkSeed(role_name="admin", permission_name="post.purge.global"),
            LinkSeed(role_name="admin", permission_name="post.category.create.global"),
            LinkSeed(role_name="admin", permission_name="post.category.get.global"),
            LinkSeed(role_name="admin", permission_name="post.category.modify.global"),
            LinkSeed(role_name="admin", permission_name="post.category.delete.global"),
            LinkSeed(role_name="admin", permission_name="user.delete.user"),
            LinkSeed(role_name="admin", permission_name="files.storage.limit.user.set"),
            LinkSeed(role_name="admin", permission_name="files.storage.limit.group.set"),
            LinkSeed(role_name="admin", permission_name="files.read"),
            LinkSeed(role_name="admin", permission_name="files.write"),
            LinkSeed(role_name="admin", permission_name="files.share"),
            LinkSeed(role_name="admin", permission_name="oauth.client.list.admin"),
            LinkSeed(role_name="admin", permission_name="oauth.client.revoke.admin"),
            LinkSeed(role_name="admin", permission_name="oauth.cimd.deny.admin"),

            # leader - csapatvezetoi jogkorok: sajat csoport(ok) es tagsag kezelese
            LinkSeed(role_name="leader", permission_name="audit.read.own"),
            LinkSeed(role_name="leader", permission_name="group.get.user"),
            LinkSeed(role_name="leader", permission_name="group.get.group"),
            LinkSeed(role_name="leader", permission_name="group.create"),
            LinkSeed(role_name="leader", permission_name="group.modify.base"),
            LinkSeed(role_name="leader", permission_name="group.create.add.usertogroup"),
            LinkSeed(role_name="leader", permission_name="group.delete.remove.userfromgroup"),
            LinkSeed(role_name="leader", permission_name="user.get.prealluser"),
            LinkSeed(role_name="leader", permission_name="user.post.post.userprofil"),
            LinkSeed(role_name="leader", permission_name="post.get.global"),
            LinkSeed(role_name="leader", permission_name="post.category.get.global"),
            LinkSeed(role_name="leader", permission_name="files.read"),
            LinkSeed(role_name="leader", permission_name="files.write"),
            LinkSeed(role_name="leader", permission_name="files.share"),

            # user - alapertelmezett, minimalis jogkor: sajat adatok es csoport megtekintese
            LinkSeed(role_name="user", permission_name="audit.read.own"),
            LinkSeed(role_name="user", permission_name="group.get.user"),
            LinkSeed(role_name="user", permission_name="group.get.group"),
            LinkSeed(role_name="user", permission_name="user.post.post.userprofil"),
            LinkSeed(role_name="user", permission_name="post.get.global"),
            LinkSeed(role_name="user", permission_name="post.category.get.global"),
            LinkSeed(role_name="user", permission_name="files.read"),
            LinkSeed(role_name="user", permission_name="files.write"),
            LinkSeed(role_name="user", permission_name="files.share"),
            # Ertesitesi inbox es beallitasok: minden szerepkor a SAJAT ertesiteseit kezelheti.
            LinkSeed(role_name="root", permission_name="notification.read"),
            LinkSeed(role_name="root", permission_name="notification.modify"),
            LinkSeed(role_name="root", permission_name="notification.action"),
            LinkSeed(role_name="admin", permission_name="notification.read"),
            LinkSeed(role_name="admin", permission_name="notification.modify"),
            LinkSeed(role_name="admin", permission_name="notification.action"),
            LinkSeed(role_name="leader", permission_name="notification.read"),
            LinkSeed(role_name="leader", permission_name="notification.modify"),
            LinkSeed(role_name="leader", permission_name="notification.action"),
            LinkSeed(role_name="user", permission_name="notification.read"),
            LinkSeed(role_name="user", permission_name="notification.modify"),
            LinkSeed(role_name="user", permission_name="notification.action"),
        ]

    def upgrade(self):
        logger.info(
            False, {},
            "Alapértelmezett szerep-jogosultság összekapcsolás konfiguráció frissítése")
        for link_seed in self.link:
            if not CheckRolePermissionExits(False, role_name=link_seed.role_name,
                                        permission_name=link_seed.permission_name):
                RoleLink(False, role_name=link_seed.role_name,
                         permission_name=link_seed.permission_name)
            else:
                logger.info(
                    False, {"role_name": link_seed.role_name, "permission_name": link_seed.permission_name},
                    "A szerep és jogosultság már össze van kötve.")
                continue
        logger.info(
            False, {},
            "Alapértelmezett szerep-jogosultság összekapcsolás konfiguráció frissítése kész")

    def downgrade(self):
        logger.info(
            False, {},
            "Alapértelmezett szerep-jogosultság összekapcsolás konfiguráció visszavonása")
        for link_seed in self.link:
            if CheckRolePermissionExits(False, role_name=link_seed.role_name,
                                        permission_name=link_seed.permission_name):
                UnLinkRolePermission(False, role_name=link_seed.role_name,
                                     permission_name=link_seed.permission_name)
            else:
                logger.info(
                    False, {"role_name": link_seed.role_name, "permission_name": link_seed.permission_name},
                    "A szerep és jogosultság nincs összekötve.")
                continue
        logger.info(
            False, {},
            "Alapértelmezett szerep-jogosultság összekapcsolás konfiguráció visszavonása kész")
