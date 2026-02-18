from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmail:
    def __new__(cls, ip: str, user_id: UUID, email: str) -> str:
        return ModifyUser(ip=ip, user_id=user_id, email=email)
