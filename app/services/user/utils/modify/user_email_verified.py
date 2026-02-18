from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmailVerified:
    def __new__(cls, ip: str, user_id: UUID, email_verified: bool) -> str:
        return ModifyUser(ip=ip, user_id=user_id, email_verified=email_verified)
