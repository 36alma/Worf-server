from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserUsername:
    """
    Felhasznalo felhasznalonevet modositja.

    Pelda:
        result = ModifyUserUsername(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            username="uj_felhasznalonev",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        username (str): Az uj felhasznalonev.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, username: str) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, username=username)
