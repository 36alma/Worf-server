import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmailVerifiedAt:
    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        email_verified_at: datetime.datetime | None,
    ) -> str:
        return ModifyUser(
            ip=ip,
            user_id=user_id,
            email_verified_at=email_verified_at,
        )
