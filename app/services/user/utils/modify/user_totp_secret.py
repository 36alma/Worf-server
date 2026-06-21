from uuid import UUID

from services.user.utils.modify.user import ModifyUser


class ModifyUserTotpSecret:
    """
    Felhasznalo TOTP titkat modositja.

    Pelda:
        result = ModifyUserTotpSecret(
            ip="203.0.113.10",
            user_id=UUID("12345678-1234-5678-1234-567812345678"),
            totp_secret="JBSWY3DPEHPK3PXP",
        )

    Args:
        ip (str): A kerest indito kliens IP cime.
        user_id (UUID): A modositando felhasznalo azonositoja.
        totp_secret (str | None): Az uj TOTP titok vagy None.

    Visszateres:
        str: A modositott mezok listaja, vagy "Nincs valtozas.".

    Kivetel:
        UserNotFoundError, DatabaseRecordError, DatabaseError:
            Tovabbitva a ModifyUser segedosztalytol.
    """
    def __new__(cls, ip: str, user_id: UUID, totp_secret: str | None) -> str:  # type: ignore[misc]
        return ModifyUser(ip=ip, user_id=user_id, totp_secret=totp_secret)
