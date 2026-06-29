from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserFullName:
    """
    Felhasznalo teljes nevet modosit.

    Pelda:
        result = ModifyUserFullName(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            full_name="Teszt Elek",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        full_name (str | None): Az uj teljes nev vagy None.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, full_name: str | None) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, full_name=full_name)
