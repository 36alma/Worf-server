from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserTotpSecret:
    def __new__(cls, ip: str, user_id: UUID, totp_secret: str | None) -> str:
        return ModifyUser(ip=ip, user_id=user_id, totp_secret=totp_secret)
