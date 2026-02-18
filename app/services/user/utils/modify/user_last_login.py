import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserLastLogin:
    def __new__(
        cls,
        ip: str,
        user_id: UUID,
        last_login: datetime.datetime | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, last_login=last_login)
