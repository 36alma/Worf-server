from services.group.utils.create.role import CreateGroupRole
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.get.roles.group_role_is_exits import GetGroupRoleIsExits
from services.group.utils.get.roles.group_role_id_from_name import GetGroupRoleIDFromName
from services.group.utils.delete.role import DeleteGroupRole
from services.group.utils.get.group_id import GroupID
from uuid import UUID
from core import RecordNotFoundError, logger


class GroupRoleSeed():
    def __init__(self, group_id: UUID | None, role_name: str,
                 role_description: str | None = None) -> None:
        self.group_id = group_id
        self.role_name = role_name
        self.role_description = role_description


class DefaultGroupRole():
    def __init__(self, ip: str) -> None:
        self.ip = ip
        self.link: list[GroupRoleSeed] = [
            GroupRoleSeed(None, role_name="Leader", role_description="Ő a csapat vezetője")
        ]
        try:
            self.group_ids = GetAllGroup(ip=ip)
        except RecordNotFoundError:
            self.group_ids = []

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

        logger.info(
            ip=self.ip,
            e=f"A csoport azonosito tipusa ervenytelen: {
                type(raw_group_id).__name__}")
        return None

    def upgrade(self):
        if self.group_ids:
            for group in self.group_ids:
                group_id = self._resolve_group_id(group.get('id'))
                if group_id is None:
                    logger.info(
                        ip=self.ip,
                        e="A csoport rekord nem tartalmaz 'id' mezőt, szerepkör létrehozás kihagyva.")
                    continue

                for role in self.link:
                    if GetGroupRoleIsExits(ip=self.ip, group_id=group_id,
                                           group_role_name=role.role_name):
                        continue
                    CreateGroupRole(
                        ip=self.ip,
                        group_id=group_id,
                        role_name=role.role_name,
                        role_description=role.role_description)
        else:
            logger.info(
                ip=self.ip,
                e="Nincs elérhető csoport, így az alapértelmezett csoport szerepkörök létrehozása kihagyva.")

    def downgrade(self, ip: str):
        if self.group_ids:
            for group in self.group_ids:
                group_id = self._resolve_group_id(group.get('id'))
                if group_id is None:
                    logger.info(
                        ip=ip, e="A csoport rekord nem tartalmaz ervenyes 'id' mezot, torles kihagyva.")
                    continue

                for role in self.link:
                    if GetGroupRoleIsExits(ip=self.ip, group_id=group_id,
                                           group_role_name=role.role_name):
                        group_role_id = GetGroupRoleIDFromName(
                            ip=ip, group_id=group_id, group_role_name=role.role_name)
                        if group_role_id:
                            if DeleteGroupRole(ip=ip, group_role_id=group_role_id):
                                logger.info(
                                    ip=ip, e=f"Csoport szerepkor torolve: group_id={group_id}, role_name={
                                        role.role_name}, group_role_id={group_role_id}")
                            else:
                                logger.info(
                                    ip=ip, e=f"Csoport szerepkor torlese sikertelen: group_id={group_id}, role_name={
                                        role.role_name}, group_role_id={group_role_id}")
                        else:
                            logger.info(
                                ip=ip,
                                e=f"A csoport szerepkor azonositoja nem talalhato: group_id={group_id}, role_name={
                                    role.role_name}")
                    else:
                        logger.info(
                            ip=ip,
                            e=f"A csoport szerepkor nem letezik, torles kihagyva: group_id={group_id}, role_name={
                                role.role_name}")
        else:
            logger.info(
                ip=ip,
                e="Nincs elerheto csoport, igy az alapertelmezett csoport szerepkorok torlese kihagyva.")
