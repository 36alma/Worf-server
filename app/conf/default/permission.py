from services.permissions.utils.create import CreatePermission
class DefaultPermissionConfig():
    def __init__(self):
        self.create_permission = CreatePermission(False, "group.create", "Group creation permission", None)