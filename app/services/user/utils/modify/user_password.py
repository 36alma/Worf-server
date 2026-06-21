from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserPassword:
    """
    Felhasznalo jelszavat modositja.

    Pelda:
        result = ModifyUserPassword(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            password="UjBiztonsagosJelszo123!",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        password (str): Az uj jelszo nyers formaban.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, ValidationError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, password: str) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, password=password)
