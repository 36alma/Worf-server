from services.permissions.utils.create import CreatePermission
from core import logger
class DefaultPermissionConfig():
    def __init__(self) -> None:
        logger.info(False,e="Default Permission config init")
    def upgrade(self):
        logger.info(False,e="Default Permission config upgrading")
        CreatePermission(False, "group.create", "Group creation permission", None)
        logger.info(False,e="Default Permission config upgrading completed")