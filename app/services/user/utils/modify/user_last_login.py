import datetime
from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserLastLogin:
    """
    Felhasznalo utolso belepesi idopontjat modositja.

    Pelda:
        result = ModifyUserLastLogin(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            last_login=datetime.datetime(2026, 2, 18, 12, 0, 0),
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        last_login (datetime.datetime | None): Az uj belepesi ido vagy None.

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
        last_login: datetime.datetime | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, last_login=last_login)
