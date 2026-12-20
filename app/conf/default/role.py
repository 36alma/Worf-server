from services.role.create import CreateRole
from services.role.delete import DeleteRole
from services.role.utils.checkroleexits import CheckRoleExits
from core import logger


class DefaultRoleConfig():
    ROLES: list[str] = ["root", "admin", "leader", "user"]

    def __init__(self) -> None:
        logger.info(False, {}, "Alapértelmezett szerep konfiguráció inicializálva.")

    def upgrade(self) -> None:
        logger.info(False, {}, "Alapértelmezett szerep konfiguráció frissítése")
        for role_name in self.ROLES:
            if not CheckRoleExits(False, role_name=role_name):
                CreateRole(ip=False, name=role_name)
            else:
                logger.info(False, {"role_name": role_name}, f"Az alapértelmezett szerep már létezik")
        logger.info(False, {}, "Alapértelmezett szerep konfiguráció frissítése kész")

    def downgrade(self) -> None:
        logger.info(False, {}, "Alapértelmezett szerep konfiguráció visszavonása")
        for role_name in self.ROLES:
            if CheckRoleExits(False, role_name=role_name):
                DeleteRole(ip=False, role_name=role_name)
            else:
                logger.info(False, {"role_name": role_name}, f"Az alapértelmezett szerep nem létezik.")
        logger.info(False, {}, "Alapértelmezett szerep konfiguráció visszavonása kész")
