from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserTelegramID:
    """
    Felhasznalo Telegram azonositojat modositja.

    Pelda:
        result = ModifyUserTelegramID(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            telegram_id=123456789,
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        telegram_id (int | None): Az uj Telegram azonosito vagy None.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, telegram_id: int | None) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, telegram_id=telegram_id)
