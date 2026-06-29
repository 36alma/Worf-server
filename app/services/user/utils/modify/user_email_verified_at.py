import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserEmailVerifiedAt:
    """
    Felhasznalo email megerositesenek idopontjat modositja.

    Pelda:
        result = ModifyUserEmailVerifiedAt(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            email_verified_at=datetime.datetime(2026, 2, 18, 10, 30, 0),
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        email_verified_at (datetime.datetime | None): Az uj idopont vagy None.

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
        email_verified_at: datetime.datetime | None,
    ) -> str:
        return ModifyUser(
            ip=ip,
            user_id=user_id,
            email_verified_at=email_verified_at,
        )
