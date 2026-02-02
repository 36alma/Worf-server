from services.permissions.utils.create import CreatePermission
class DefaultPermissionConfig():
    def upgrade(self):
        CreatePermission(False, "group.create", "Group creation permission", None)
