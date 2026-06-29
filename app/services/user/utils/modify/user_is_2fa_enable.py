from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserIs2faEnable:
    """
    Felhasznalo ketfaktoros hitelesitesi allapotat modositja.

    Pelda:
        result = ModifyUserIs2faEnable(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            is_2fa_enable=True,
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        is_2fa_enable (bool): Az uj 2FA allapot.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, is_2fa_enable: bool) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, is_2fa_enable=is_2fa_enable)
