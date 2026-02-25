from services.group.utils.create.role import CreateGroupRole
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.get.roles.group_role_is_exits import GetGroupRoleIsExits
from services.group.utils.get.roles.group_role_id_from_name import GetGroupRoleIDFromName
from services.group.utils.delete.role import DeleteGroupRole
from uuid import UUID
from core import logger
class GroupRoleSeed():
    def __init__(self, group_id: UUID|None, role_name: str, role_description: str | None = None) -> None:
        self.group_id = group_id
        self.role_name = role_name
        self.role_description = role_description

class DefaultGroupRole():
    def __init__(self,ip:str) -> None:
        self.ip = ip
        self.link:list[GroupRoleSeed] =[
            GroupRoleSeed(None,role_name="Leader",role_description="Ő a csapat vezetője")
        ]
        self.group_ids = GetAllGroup(ip=ip)


    def upgrade(self):
        if self.group_ids:
            for group in self.group_ids:
                group_id = group.get('id')
                if group_id:
                    for role in self.link:
                        if isinstance(group_id,str):
                            if GetGroupRoleIsExits(ip=self.ip,group_id=UUID(group_id),group_role_name=role.role_name):
                                continue
                            else:
                                CreateGroupRole(ip=self.ip,group_id=UUID(group_id),role_name=role.role_name,role_description=role.role_description)
                        else:
                            logger.info(ip=self.ip,e=f"A csoport azonosító típusa érvénytelen: {type(group_id).__name__}") 
                else:
                    logger.info(ip=self.ip,e="A csoport rekord nem tartalmaz 'id' mezőt, szerepkör létrehozás kihagyva.")
        else:
            logger.info(ip=self.ip,e="Nincs elérhető csoport, így az alapértelmezett csoport szerepkörök létrehozása kihagyva.")


    def downgrade(self,ip:str):
        if self.group_ids:
            for group in self.group_ids:
                group_id = group.get('id')
                if isinstance(group_id,str):
                    for role in self.link:
                        if GetGroupRoleIsExits(ip=self.ip,group_id=UUID(group_id),group_role_name=role.role_name):
                            group_role_id = GetGroupRoleIDFromName(ip=ip,group_id=UUID(group_id),group_role_name=role.role_name)
                            if group_role_id:
                                if DeleteGroupRole(ip=ip,group_role_id=group_role_id):
                                    logger.info(ip=ip,e=f"Csoport szerepkör törölve: group_id={group_id}, role_name={role.role_name}, group_role_id={group_role_id}")
                                else:
                                    logger.info(ip=ip,e=f"Csoport szerepkör törlése sikertelen: group_id={group_id}, role_name={role.role_name}, group_role_id={group_role_id}")
                            else:
                                logger.info(ip=ip,e=f"A csoport szerepkör azonosítója nem található: group_id={group_id}, role_name={role.role_name}")
                        else:
                            logger.info(ip=ip,e=f"A csoport szerepkör nem létezik, törlés kihagyva: group_id={group_id}, role_name={role.role_name}")
                else:
                    logger.info(ip=ip,e=f"A csoport azonosító típusa érvénytelen: {type(group_id).__name__}")
        else:
            logger.info(ip=ip,e="Nincs elérhető csoport, így az alapértelmezett csoport szerepkörök törlése kihagyva.")
