from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.security import account_notices
from uuid import UUID

from db.session import SessionLocal
from models import user_model
from core import DatabaseError, UserNotFoundError, logger
from sqlalchemy.exc import SQLAlchemyError


class MFAEmailEnable():
    """
    Email alapú MFA bekapcsolása egy felhasználónál.

    A megadott felhasználónál aktiválja a 2FA-t, a típust EMAIL-re állítja,
    és törli az esetleges TOTP titkot.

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
                        db_user.is_2fa_enable = True
                        db_user.totp_type = user_model.Totp_Type.EMAIL
                        db_user.totp_secret = None
                        audit.record(Session, AuditAction.ACCOUNT_MFA_CHANGED, target=user_id)
                        account_notices.credential_changes(Session, ip, db_user, {"is_2fa_enable"})
                        logger.auth(
                            ip, {"event": "MFAEmailEnable", "user_id": str(user_id)}, "Email MFA sikeresen engedelyezve.")
                        return True
                    else:
                        logger.debug(
                            ip, {"event": "MFAEmailEnableNotFound", "user_id": str(user_id)}, "Email MFA engedelyezese sikertelen, felhasznalo nem talalhato.")
                        raise UserNotFoundError(
                            ip=ip,
                            message="A felhasznalo nem talalhato.",
                            extra={"user_id": str(user_id)},
                        )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message="Email MFA engedelyezese kozben adatbazis hiba tortent.",
                        extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                    )
