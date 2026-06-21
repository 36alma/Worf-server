from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmail:
    """
    Felhasznalo email cimet modosit.

    Pelda:
        result = ModifyUserEmail(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            email="uj.email@example.com",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        email (str): Az uj email cim.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, email: str) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, email=email)
