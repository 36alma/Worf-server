from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserIsActive:
    def __new__(cls, ip: str, user_id: UUID, is_active: bool) -> str:
        return ModifyUser(ip=ip, user_id=user_id, is_active=is_active)
