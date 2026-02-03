from services.role.link import RoleLink
from services.role.unlink import UnLinkRolePermission
from core import logger
class DefaultLinkRolePermissionConfig():
    def __init__(self):
        logger.info(ip=False,e="Default Link Role Permission Config init.")
    def upgrade(self):
        logger.info(ip=False,e="Default Link Role Permission Config upgrading")
        RoleLink(False,role_name="root",permission_name="group.create")
        logger.info(ip=False,e="Default Link Role Permission Config upgrading completed")
    def downgrade(self):
        logger.info(ip=False,e="Default Link Role Permission Config downgrading")
        UnLinkRolePermission(False,role_name="root",permission_name="group.create")
        logger.info(ip=False,e="Default Link Role Permission Config downgrading completed")
