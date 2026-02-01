from services.role.create import CreateRole
class DefaultRoleConfig():
    def __init__(self) -> None:
        CreateRole(ip=False,name="root")
        CreateRole(ip=False,name="admin")
        CreateRole(ip=False,name="leader")
        CreateRole(ip=False,name="user")