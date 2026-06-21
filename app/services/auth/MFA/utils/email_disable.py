from uuid import UUID

from db.session import SessionLocal
from models import user_model
from core import DatabaseError, UserNotFoundError, logger
from sqlalchemy.exc import SQLAlchemyError


class MFAEmailDisable():
    """
    Email alapú MFA kikapcsolása egy felhasználónál.

    A megadott felhasználónál kikapcsolja a 2FA-t, nullázza az MFA típust,
    és törli az esetleges korábbi TOTP titkot.

    Args:
        ip (str): Kliens IP cím hibakezeléshez/naplózáshoz.
        user_id (UUID): A módosítandó felhasználó azonosítója.

    Returns:
        bool: `True`, ha a felhasználó megtalálható és a módosítás sikeres.

    Raises:
        UserNotFoundError: Ha a felhasználó nem található.
        DatabaseError: SQLAlchemy adatbázis hiba esetén.
    """
    def __new__(cls, ip: str, user_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_user = Session.query(
                        user_model.User).filter(
                        user_model.User.id == user_id).first()
                    if db_user:
                        db_user.is_2fa_enable = False
                        db_user.totp_type = None
                        db_user.totp_secret = None
                        logger.auth(
                            ip=ip,
                            types="MFAEmailDisable",
                            e=f"(USER_ID:{user_id}) Email MFA sikeresen letiltva.",
                        )
                        return True
                    else:
                        logger.debug(
                            ip=ip,
                            e=f"(USER_ID:{user_id}) Email MFA letiltasa sikertelen, felhasznalo nem talalhato.",
                        )
                        raise UserNotFoundError(
                            ip=ip,
                            message=f"(USER_ID:{user_id}) A felhasznalo nem talalhato.",
                        )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message=f"(USER_ID:{user_id}) Email MFA letiltasa kozben adatbazis hiba tortent. {exc}",
                    )
