import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserTotpEnableAt:
    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        totp_enable_at: datetime.datetime | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, totp_enable_at=totp_enable_at)
