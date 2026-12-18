from models.user.user_model import User, Totp_Type
from db.session import SessionLocal
from core import logger, UserTOTPMismatch, UserNotFoundError, RecordNotFoundError, User2faTypeError, User2faDisable, UserIsInactive, UserTotpFormatError
import pyotp
from uuid import UUID


class TotpCheck():
    # type: ignore[misc]
    def __new__(cls, ip: str, user_id: UUID, user_totp_number: str) -> None | bool:
        if len(user_totp_number) != 6:
            raise UserTotpFormatError(message="A TOTP kód formátuma érvénytelen.", extra={}, ip=ip)

        with SessionLocal() as Session:
            db_user = Session.query(User).filter(User.id == user_id).first()

        if db_user is None:
            raise UserNotFoundError(message="A felhasználó nem található.", extra={}, ip=ip)

        if not db_user.is_active:
            raise UserIsInactive(message="A felhasználó inaktív.", extra={}, ip=ip)

        if not db_user.is_2fa_enable:
            raise User2faDisable(
                message="A kétlépcsős hitelesítés ki van kapcsolva.", extra={}, ip=ip)

        if db_user.totp_type != Totp_Type.TOTP:
            raise User2faTypeError(
                message="A felhasználó nem TOTP alapú 2FA-t használ.", extra={}, ip=ip)

        if db_user.totp_secret is None:
            raise RecordNotFoundError(
                message="A felhasználóhoz nem tartozik TOTP titok.", extra={}, ip=ip)

        secret: str = db_user.totp_secret
        totp = pyotp.TOTP(secret)
        if totp.verify(user_totp_number):
            logger.auth(ip, {}, "Sikeres TOTP ellenőrzés.")
            return True
        else:
            raise UserTOTPMismatch(
                message="Hibás TOTP kód.", extra={}, ip=ip)
