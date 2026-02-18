from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserPassword:
    def __new__(cls, ip: str, user_id: UUID, password: str) -> str:
        return ModifyUser(ip=ip, user_id=user_id, password=password)
