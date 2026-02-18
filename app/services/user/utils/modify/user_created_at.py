import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserCreatedAt:
    def __new__(cls, ip: str, user_id: UUID, created_at: datetime.datetime) -> str:
        return ModifyUser(ip=ip, user_id=user_id, created_at=created_at)
