from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserUsername:
    def __new__(cls, ip: str, user_id: UUID, username: str) -> str:
        return ModifyUser(ip=ip, user_id=user_id, username=username)
