from services.group.utils.create.permission import CreateGroupPermission
from services.group.utils.delete.permission import DeleteGroupPermission
from services.group.utils.get.permission.group_permission_id_from_name import (
    GetGroupPermissionIDFromName,
)
from services.group.utils.get.permission.group_permission_is_exits import (
    GetGroupPermissionIsExits,
)
from core import logger


class GroupPermissionSeed:
    def __init__(self, permission_name: str, permission_description: str | None = None) -> None:
        self.permission_name = permission_name
        self.permission_description = permission_description


class DefaultGroupPermission:
    def __init__(self, ip: str) -> None:
        self.ip = ip
        self.link: list[GroupPermissionSeed] = [
            GroupPermissionSeed(
                permission_name="group.audit.read",
                permission_description="Csoport audit naplojanak megtekintese",
            ),
            GroupPermissionSeed(
                permission_name="group.role.create",
                permission_description="Csoport szerepkor letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.role.get",
                permission_description="Csoport szerepkorok lekerdezesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.role.modify",
                permission_description="Csoport szerepkor modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.role.delete",
                permission_description="Csoport szerepkor torlesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.permission.get.all",
                permission_description="Csoport jogosultsagok lekerdezesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.role.permission.set.fixed",
                permission_description="Fix csoport jogosultsagok beallitasanak joga",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.read",
                permission_description="Csoport naptar olvasasi jogosultsag",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.write",
                permission_description="Csoport naptar modositas jogosultsag",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.read",
                permission_description="Csoport naptar esemenyek olvasasi jogosultsag",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.write",
                permission_description="Csoport naptar esemenyek modositas jogosultsag",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.rsvp",
                permission_description="Sajat RSVP valasz adasanak jogosultsaga esemenyre",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.invite",
                permission_description="Mas tag felkeresenek jogosultsaga esemenyre",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.attendance.read",
                permission_description="Esemeny jelenleti listajanak olvasasi jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.calendar.event.attendance.mark",
                permission_description="Esemeny tenyleges jelenletenek (utolagos) jelolesi jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.create",
                permission_description="Csoportos bejegyzes letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.read",
                permission_description="Csoportos bejegyzesek lekerdezesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.modify",
                permission_description="Csoportos bejegyzes modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.delete",
                permission_description="Csoportos bejegyzes torlesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.modify.other",
                permission_description=(
                    "Mas felhasznalo csoporthoz kotott bejegyzesenek modositasi jogosultsaga"
                ),
            ),
            GroupPermissionSeed(
                permission_name="group.post.delete.other",
                permission_description=(
                    "Mas felhasznalo csoporthoz kotott bejegyzesenek torlesi jogosultsaga"
                ),
            ),
            GroupPermissionSeed(
                permission_name="group.post.restore",
                permission_description="Csoportos bejegyzes visszaallitasanak jogosultsaga a kukabol",
            ),
            GroupPermissionSeed(
                permission_name="group.post.purge",
                permission_description="Csoportos bejegyzes vegleges torlesenek jogosultsaga a kukabol",
            ),
            GroupPermissionSeed(
                permission_name="group.post.tag.manage",
                permission_description="Csoportos bejegyzes cimkek kezelesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.comment.create",
                permission_description="Csoportos bejegyzeshez hozzaszolas es reakcio jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.comment.delete.other",
                permission_description="Mas hozzaszolasanak torlese csoportos bejegyzesnel",
            ),
            GroupPermissionSeed(
                permission_name="group.post.review",
                permission_description="Csoportos bejegyzesek jovahagyasanak es elutasitasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.review.manage",
                permission_description="A csoport kotelezo bejegyzes-jovahagyas beallitasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.pin",
                permission_description="Csoportos bejegyzes kituzesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.post.category.create",
                permission_description="Post kategoria letrehozasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.post.category.read",
                permission_description="Post kategoriak lekerdezesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.post.category.modify",
                permission_description="Post kategoria modositasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.post.category.delete",
                permission_description="Post kategoria torlesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.create",
                permission_description="Csoport task letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.task.read",
                permission_description="Csoport task olvasasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.task.modify",
                permission_description="Csoport task modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.task.delete",
                permission_description="Csoport task torlesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.task.category.create",
                permission_description="Task kategoria letrehozasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.category.read",
                permission_description="Task kategoriak lekerdezesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.category.modify",
                permission_description="Task kategoria modositasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.category.delete",
                permission_description="Task kategoria torlesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.comment.create",
                permission_description="Task komment letrehozasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.comment.read",
                permission_description="Task kommentek lekerdezesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.comment.modify",
                permission_description="Task komment modositasanak jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.task.comment.delete",
                permission_description="Task komment torlesenek jogosultsaga csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.create",
                permission_description="Csoport sprint letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.read",
                permission_description="Csoport sprintek olvasasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.modify",
                permission_description="Csoport sprint modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.delete",
                permission_description="Csoport sprint torlesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.start",
                permission_description="Csoport sprint elinditasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.sprint.close",
                permission_description="Csoport sprint lezarasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.poll.create",
                permission_description="Csoport szavazas letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.poll.read",
                permission_description="Csoport szavazas olvasasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.poll.modify",
                permission_description="Csoport szavazas modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.poll.delete",
                permission_description="Csoport szavazas torlesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.poll.vote",
                permission_description="Csoport szavazasan valo szavazas jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.file.upload",
                permission_description="Fajlfeltoltes joga a csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.file.read",
                permission_description="Fajlok letoltesenek joga a csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.file.share",
                permission_description="Fajlok megosztasanak joga a csoportban",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.create",
                permission_description="Jegyzokonyv letrehozasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.read",
                permission_description="Jegyzokonyvek lekerdezesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.modify",
                permission_description="Jegyzokonyv (piszkozat) modositasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.delete",
                permission_description="Jegyzokonyv torlesenek es kukabol visszaallitasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.archive",
                permission_description="Jegyzokonyv archivalasanak es archivalas visszavonasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.attachment.manage",
                permission_description="Jegyzokonyv mellekletek kezelesenek jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.finalize",
                permission_description="Jegyzokonyv velemenyezesre lezarasanak jogosultsaga",
            ),
            GroupPermissionSeed(
                permission_name="group.minutes.approve",
                permission_description="Jegyzokonyv hitelesitoi jovahagyasanak/elutasitasanak jogosultsaga",
            ),
        ]

    def upgrade(self) -> None:
        logger.info(self.ip, {}, "Alapertelmezett csoport-jogosultsag konfiguracio frissitese")
        for permission in self.link:
            if GetGroupPermissionIsExits(
                    ip=self.ip, group_permission_name=permission.permission_name):
                logger.info(
                    self.ip, {"permission_name":permission.permission_name},
                    (
                        "Az alapertelmezett csoport-jogosultsag mar letezik."
                    ),
                )
                continue

            CreateGroupPermission(
                ip=self.ip,
                group_permission_name=permission.permission_name,
                description=permission.permission_description,
            )
        logger.info(ip=self.ip, extra={}, msg="Alapertelmezett csoport-jogosultsag konfiguracio frissitese kesz")

    def downgrade(self) -> None:
        logger.info(ip=self.ip, extra={}, msg="Alapertelmezett csoport-jogosultsag konfiguracio visszavonasa")
        for permission in self.link:
            if not GetGroupPermissionIsExits(
                    ip=self.ip, group_permission_name=permission.permission_name):
                logger.info(
                    ip=self.ip,
                    extra={"permission_name":permission.permission_name},
                    msg="A csoport-jogosultsag nem letezik, torles kihagyva.",
                )
                continue

            group_permission_id = GetGroupPermissionIDFromName(
                ip=self.ip,
                group_permission_name=permission.permission_name,
            )
            DeleteGroupPermission(ip=self.ip, group_permission_id=group_permission_id)
        logger.info(
            ip=self.ip,
            extra={},
            msg="Alapertelmezett csoport-jogosultsag konfiguracio visszavonasa kesz")
