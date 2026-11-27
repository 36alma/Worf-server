from uuid import UUID

from core import logger
from services.group.utils.create.linkroleandpermission import LinkRoleAndPermission
from services.group.utils.delete.unlinkroleandpermission import UnlinkRoleAndPermission
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.get.permission.group_permission_id_from_name import (
    GetGroupPermissionIDFromName,
)
from services.group.utils.get.permission.group_permission_is_exits import (
    GetGroupPermissionIsExits,
)
from services.group.utils.get.roleandpermissionislinked import RoleAndPermissionIsLinked
from services.group.utils.get.roles.group_role_id_from_name import GetGroupRoleIDFromName
from services.group.utils.get.roles.group_role_is_exits import GetGroupRoleIsExits
from services.group.utils.get.group_id import GroupID


class GroupLinkSeed:
    def __init__(self, role_name: str, permission_name: str) -> None:
        self.role_name = role_name
        self.permission_name = permission_name


class DefaultGroupLinkPermission:
    def __init__(self, ip: str) -> None:
        self.ip = ip
        self.link: list[GroupLinkSeed] = [
            GroupLinkSeed(role_name="Leader", permission_name="group.role.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.role.get"),
            GroupLinkSeed(role_name="Leader", permission_name="group.role.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.role.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.permission.get.all"),
            GroupLinkSeed(role_name="Leader", permission_name="group.role.permission.set.fixed"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.write"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.write"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.rsvp"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.invite"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.attendance.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.calendar.event.attendance.mark"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.modify.other"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.delete.other"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.pin"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.review"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.review.manage"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.comment.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.comment.delete.other"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.tag.manage"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.restore"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.purge"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.category.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.category.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.category.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.post.category.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.category.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.category.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.category.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.category.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.comment.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.comment.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.comment.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.task.comment.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.start"),
            GroupLinkSeed(role_name="Leader", permission_name="group.sprint.close"),
            GroupLinkSeed(role_name="Leader", permission_name="group.poll.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.poll.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.poll.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.poll.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.poll.vote"),
            GroupLinkSeed(role_name="Leader", permission_name="group.file.upload"),
            GroupLinkSeed(role_name="Leader", permission_name="group.file.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.create"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.read"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.modify"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.delete"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.archive"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.attachment.manage"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.finalize"),
            GroupLinkSeed(role_name="Leader", permission_name="group.minutes.approve"),
        ]

    def _resolve_group_id(self, raw_group_id: object) -> UUID | None:
        if isinstance(raw_group_id, UUID):
            return raw_group_id

        if isinstance(raw_group_id, str):
            cleaned = raw_group_id.strip()
            if not cleaned:
                return None

            try:
                return UUID(cleaned)
            except ValueError:
                try:
                    return GroupID().decode(cleaned)
                except Exception:
                    logger.info(ip=self.ip, e=f"Ervenytelen group_id formatum: {raw_group_id}")
                    return None

        logger.info(ip=self.ip, e=f"Ervenytelen group_id tipus: {type(raw_group_id).__name__}")
        return None

    def upgrade(self) -> None:
        logger.info(
            ip=self.ip,
            e="Alapertelmezett csoport role-permission link konfiguracio frissitese")
        groups = GetAllGroup(ip=self.ip)
        if not groups:
            logger.info(ip=self.ip, e="Nincs elerheto csoport, a csoport link seed kihagyva.")
            return

        for group in groups:
            group_id = self._resolve_group_id(group.get("id"))
            if group_id is None:
                continue

            for link_seed in self.link:
                if not GetGroupRoleIsExits(
                    ip=self.ip,
                    group_id=group_id,
                    group_role_name=link_seed.role_name,
                ):
                    logger.info(
                        ip=self.ip,
                        e=(
                            "Csoportszerepkor nem talalhato, link letrehozas kihagyva: "
                            f"GROUP_ID:{group_id} ROLE:{link_seed.role_name}"
                        ),
                    )
                    continue

                if not GetGroupPermissionIsExits(
                    ip=self.ip,
                    group_permission_name=link_seed.permission_name,
                ):
                    logger.info(
                        ip=self.ip,
                        e=(
                            "Csoportjogosultsag nem talalhato, link letrehozas kihagyva: "
                            f"PERMISSION:{link_seed.permission_name}"
                        ),
                    )
                    continue

                if RoleAndPermissionIsLinked(
                    ip=self.ip,
                    group_id=group_id,
                    group_role_name=link_seed.role_name,
                    group_permission_name=link_seed.permission_name,
                ):
                    logger.info(
                        ip=self.ip,
                        e=(
                            "A role-permission kapcsolat mar letezik: "
                            f"GROUP_ID:{group_id} ROLE:{link_seed.role_name} "
                            f"PERMISSION:{link_seed.permission_name}"
                        ),
                    )
                    continue

                group_role_id = GetGroupRoleIDFromName(
                    ip=self.ip,
                    group_id=group_id,
                    group_role_name=link_seed.role_name,
                )
                group_permission_id = GetGroupPermissionIDFromName(
                    ip=self.ip,
                    group_permission_name=link_seed.permission_name,
                )
                LinkRoleAndPermission(
                    ip=self.ip,
                    group_role_id=group_role_id,
                    group_permission_id=group_permission_id,
                )

        logger.info(
            ip=self.ip,
            e="Alapertelmezett csoport role-permission link konfiguracio frissitese kesz")

    def downgrade(self) -> None:
        logger.info(
            ip=self.ip,
            e="Alapertelmezett csoport role-permission link konfiguracio visszavonasa")
        groups = GetAllGroup(ip=self.ip)
        if not groups:
            logger.info(ip=self.ip, e="Nincs elerheto csoport, a csoport link torles kihagyva.")
            return

        for group in groups:
            group_id = self._resolve_group_id(group.get("id"))
            if group_id is None:
                continue

            for link_seed in self.link:
                if not RoleAndPermissionIsLinked(
                    ip=self.ip,
                    group_id=group_id,
                    group_role_name=link_seed.role_name,
                    group_permission_name=link_seed.permission_name,
                ):
                    logger.info(
                        ip=self.ip,
                        e=(
                            "A role-permission kapcsolat nem letezik, unlink kihagyva: "
                            f"GROUP_ID:{group_id} ROLE:{link_seed.role_name} "
                            f"PERMISSION:{link_seed.permission_name}"
                        ),
                    )
                    continue

                group_role_id = GetGroupRoleIDFromName(
                    ip=self.ip,
                    group_id=group_id,
                    group_role_name=link_seed.role_name,
                )
                group_permission_id = GetGroupPermissionIDFromName(
                    ip=self.ip,
                    group_permission_name=link_seed.permission_name,
                )
                UnlinkRoleAndPermission(
                    ip=self.ip,
                    group_role_id=group_role_id,
                    group_permission_id=group_permission_id,
                )

        logger.info(
            ip=self.ip,
            e="Alapertelmezett csoport role-permission link konfiguracio visszavonasa kesz")
