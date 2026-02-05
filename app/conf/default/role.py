from services.role.create import CreateRole
from services.role.delete import DeleteRole
from services.role.utils.checkroleexits import CheckRoleExits
from core import logger


class DefaultRoleConfig():
    def __init__(self) -> None:
        logger.info(ip=False, e="Alapértelmezett szerep konfiguráció inicializálva.")
        global roles
        roles = ["root","admin","leader","user"]
    def upgrade(self) -> None:
        logger.info(ip=False, e="Alapértelmezett szerep konfiguráció frissítése")
        for role_name in roles:
            if CheckRoleExits(False,role_name=role_name) == False:
                CreateRole(ip=False,name=role_name)
            else:
                logger.info(ip=False, e=f"Az alapértelmezett szerep már létezik: {role_name}")
        logger.info(ip=False, e="Alapértelmezett szerep konfiguráció frissítése kész")
    def downgrade(self):
        logger.info(ip=False, e="Alapértelmezett szerep konfiguráció visszavonása")
        for role_name in roles:
            if CheckRoleExits(False,role_name=role_name) == True:
                DeleteRole(ip=False,role_name=role_name)
            else:
                logger.info(ip=False, e=f"Az alapértelmezett szerep nem létezik: {role_name}")
        logger.info(ip=False, e="Alapértelmezett szerep konfiguráció visszavonása kész")
