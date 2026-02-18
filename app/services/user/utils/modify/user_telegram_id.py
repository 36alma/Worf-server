from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserTelegramID:
    def __new__(cls, ip: str, user_id: UUID, telegram_id: int | None) -> str:
        return ModifyUser(ip=ip, user_id=user_id, telegram_id=telegram_id)
