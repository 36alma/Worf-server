from services.role.create import CreateRole
from services.role.delete import DeleteRole
from core import logger
class DefaultRoleConfig():
    def __init__(self) -> None:
        logger.info(False,e="Default Role config init")
    def upgrade(self) -> None:
        logger.info(False,e="Default Role config upgrading")
        CreateRole(ip=False,name="root")
        CreateRole(ip=False,name="admin")
        CreateRole(ip=False,name="leader")
        CreateRole(ip=False,name="user")
        logger.info(False,e="Default Role config upgrading completed")
    def downgrade(self):
        logger.info(False,e="Default Role config downgrading")
        DeleteRole(ip=False,role_name="root")
        DeleteRole(ip=False,role_name="admin")
        DeleteRole(ip=False,role_name="leader")
        DeleteRole(ip=False,role_name="user")
        logger.info(False,e="Default Role config downgrading completed")
