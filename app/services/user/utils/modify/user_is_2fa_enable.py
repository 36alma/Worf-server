from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserIs2faEnable:
    def __new__(cls, ip: str, user_id: UUID, is_2fa_enable: bool) -> str:
        return ModifyUser(ip=ip, user_id=user_id, is_2fa_enable=is_2fa_enable)
