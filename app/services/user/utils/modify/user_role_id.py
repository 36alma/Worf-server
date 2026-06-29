from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserRoleID:
    """
    Felhasznalo szerepkor azonositojat modositja.

    Pelda:
        result = ModifyUserRoleID(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            role_id=UUID("87654321-4321-8765-4321-876543218765"),
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        role_id (UUID | None): Az uj role azonosito vagy None.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, role_id: UUID | None) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, role_id=role_id)
