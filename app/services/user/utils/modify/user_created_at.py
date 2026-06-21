import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserCreatedAt:
    """
    Felhasznalo created_at mezojet modositja.

    Pelda:
        result = ModifyUserCreatedAt(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            created_at=datetime.datetime(2026, 1, 1, 8, 0, 0),
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        created_at (datetime.datetime): Az uj letrehozasi ido.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, created_at: datetime.datetime) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, created_at=created_at)
