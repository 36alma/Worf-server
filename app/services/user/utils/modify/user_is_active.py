from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserIsActive:
    """
    Felhasznalo aktiv allapotat modositja.

    Pelda:
        result = ModifyUserIsActive(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            is_active=False,
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        is_active (bool): Az uj aktiv allapot.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, is_active: bool) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, is_active=is_active)
