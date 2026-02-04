from services.permissions.utils.create import CreatePermission
from services.permissions.utils.checkpermissionexits import CheckPermissionExits
from core import logger
class DefaultPermissionConfig():
    def __init__(self) -> None:
        logger.info(False,e="Default Permission config init")
    def upgrade(self):
        logger.info(False,e="Default Permission config upgrading")
        if CheckPermissionExits(False,permission_name="group.create") == False:
            CreatePermission(False, "group.create", "Group creation permission", None)
        else:
            logger.info(False,e="Default permission already exists: group.create")
        logger.info(False,e="Default Permission config upgrading completed")
