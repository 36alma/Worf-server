import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserModifiedAt:
    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        modified_at: datetime.datetime | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, modified_at=modified_at)
