from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserFullName:
    def __new__(cls, ip: str, user_id: UUID, full_name: str | None) -> str:
        return ModifyUser(ip=ip, user_id=user_id, full_name=full_name)
