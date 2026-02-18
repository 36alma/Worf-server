from uuid import UUID

from models import user_model
from services.user.utils.modify.user import ModifyUser


class ModifyUserTotpType:
    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        totp_type: user_model.Totp_Type | str | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, totp_type=totp_type)
