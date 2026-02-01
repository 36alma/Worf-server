from services.role.create import CreateRole
from services.role.delete import DeleteRole
class DefaultRoleConfig():
    def upgrade(self) -> None:
        CreateRole(ip=False,name="root")
        CreateRole(ip=False,name="admin")
        CreateRole(ip=False,name="leader")
        CreateRole(ip=False,name="user")
    def downgrade(self):
        DeleteRole(ip=False,role_name="root")
        DeleteRole(ip=False,role_name="admin")
        DeleteRole(ip=False,role_name="leader")
        DeleteRole(ip=False,role_name="user")