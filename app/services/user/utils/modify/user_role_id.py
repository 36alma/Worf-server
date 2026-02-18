from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserRoleID:
    def __new__(cls, ip: str, user_id: UUID, role_id: UUID | None) -> str:
        return ModifyUser(ip=ip, user_id=user_id, role_id=role_id)
