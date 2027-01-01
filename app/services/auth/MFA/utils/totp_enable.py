from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.security import account_notices
from uuid import UUID
import pyotp
from services.auth.MFA.utils.totp_cover import TOTP_Cover
from models import user_model
from db.session import SessionLocal
from core import DatabaseError, UserNotFoundError, config, logger
from sqlalchemy.exc import SQLAlchemyError


class MFATotpEnable():
    """
    TOTP alapú MFA bekapcsolásához szükséges titok előállítása és mentése.

    A megadott felhasználóhoz új TOTP secretet generál, titkosítva eltárolja,
    majd visszaadja a plaintext secretet és az authenticator alkalmazáshoz
    használható provisioning URI-t.

    Args:
        ip (str): Kliens IP cím hibakezeléshez/naplózáshoz.
        user_id (UUID): A módosítandó felhasználó azonosítója.

    Returns:
        dict[str, str] | None: Siker esetén `{"secret": ..., "uri": ...}`.

    Raises:
        UserNotFoundError: Ha a felhasználó nem található.
        DatabaseError: SQLAlchemy adatbázis hiba esetén.
    """
    def __new__(cls, ip: str, user_id: UUID):  # type: ignore[misc]
        raw_secret = pyotp.random_base32()
        en_secret = TOTP_Cover().encode(raw_secret)
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_user = Session.query(
                        user_model.User).filter(
                        user_model.User.id == user_id).first()
                    if db_user:
                        if db_user.totp_type == user_model.Totp_Type.TOTP:
                            db_user.totp_secret = en_secret
                            audit.record(Session, AuditAction.ACCOUNT_MFA_CHANGED, target=user_id)
                            account_notices.credential_changes(Session, ip, db_user, {"totp_secret"})
                            totp = pyotp.TOTP(raw_secret)
                            uri = totp.provisioning_uri(
                                name=db_user.email, issuer_name=config.APP_NAME)
                            logger.auth(
                                ip, {"event": "MFATotpEnable", "user_id": str(user_id)}, "TOTP MFA sikeresen engedelyezve.")
                            return {"secret": raw_secret, "uri": uri}
                    else:
                        logger.debug(
                            ip, {"event": "MFATotpEnableNotFound", "user_id": str(user_id)}, "TOTP MFA engedelyezese sikertelen, felhasznalo nem talalhato.")
                        raise UserNotFoundError(
                            ip=ip,
                            message="A felhasznalo nem talalhato.",
                            extra={"user_id": str(user_id)},
                        )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message="TOTP MFA engedelyezese kozben adatbazis hiba tortent.",
                        extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                    )
