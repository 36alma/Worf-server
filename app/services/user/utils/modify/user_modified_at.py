import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserModifiedAt:
    """
    Felhasznalo modified_at mezojet modositja.

    Pelda:
        result = ModifyUserModifiedAt(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            modified_at=datetime.datetime(2026, 2, 18, 12, 30, 0),
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        modified_at (datetime.datetime | None): Az uj modositasi ido vagy None.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        user_id: UUID,
        modified_at: datetime.datetime | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, modified_at=modified_at)
