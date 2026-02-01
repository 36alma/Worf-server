from services.role.link import RoleLink
from services.role.unlink import UnLinkRolePermission
class DefaultLinkRolePermissionConfig():
    def upgrade(self):
        RoleLink(False,role_name="root",permission_name="group.create")
    def downgrade(self):
        UnLinkRolePermission(False,role_name="root",permission_name="group.create")