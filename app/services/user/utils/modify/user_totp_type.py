from uuid import UUID

from models import user_model
from services.user.utils.modify.user import ModifyUser


class ModifyUserTotpType:
    """
    Felhasznalo TOTP tipusat modositja.

    Pelda:
        result = ModifyUserTotpType(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            totp_type="EMAIL",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        totp_type (user_model.Totp_Type | str | None): Az uj TOTP tipus.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, ValidationError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        user_id: UUID,
        totp_type: user_model.Totp_Type | str | None,
    ) -> str:
        return ModifyUser(ip=ip, user_id=user_id, totp_type=totp_type)
