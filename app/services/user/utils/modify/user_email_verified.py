from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmailVerified:
    """
    Felhasznalo email megerositettsegi allapotat modositja.

    Pelda:
        result = ModifyUserEmailVerified(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            email_verified=True,
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        email_verified (bool): Az uj email megerositett allapot.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, email_verified: bool) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, email_verified=email_verified)
