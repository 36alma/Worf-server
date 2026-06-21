from models.user.user_model import User, Totp_Type
from db.session import SessionLocal
from core import logger, UserTOTPMismatch, UserNotFoundError, RecordNotFoundError, User2faTypeError, User2faDisable, UserIsInactive, UserTotpFormatError
import pyotp
from uuid import UUID


class TotpCheck():
    # type: ignore[misc]
    def __new__(cls, ip: str, user_id: UUID, user_totp_number: str) -> None | bool:
        if len(user_totp_number) == 6:
            with SessionLocal() as Session:
                db_user = Session.query(User).filter(User.id == user_id).first()
                if db_user:
                    if db_user.is_active == True:
                        if db_user.is_2fa_enable == True:
                            if db_user.totp_type == Totp_Type.TOTP:
                                if db_user.totp_secret is not None:
                                    secret: str = db_user.totp_secret
                                    totp = pyotp.TOTP(secret)
                                    if totp.verify(user_totp_number):
                                        logger.auth(
                                            ip=ip, types="TotpCheck", e=f"(User_id: {
                                                db_user.id}) Sikeres TOTP ellenőrzés.")
                                        return True
                                    else:
                                        raise UserTOTPMismatch(
                                            f"(User_id: {db_user.id}) Hibás TOTP kód.")
                                else:
                                    raise RecordNotFoundError(
                                        f"(User_id: {db_user.id}) A felhasználóhoz nem tartozik TOTP titok.")
                            else:
                                raise User2faTypeError(
                                    f"(User_id: {db_user.id}) A felhasználó nem TOTP alapú 2FA-t használ.")
                        elif db_user.is_2fa_enable == False:
                            raise User2faDisable(
                                f"(User_id: {db_user.id}) A kétlépcsős hitelesítés ki van kapcsolva.")
                    elif db_user.is_active == False:
                        raise UserIsInactive(f"(User_id:{db_user.id}) A felhasználó inaktív.")
                else:
                    raise UserNotFoundError(f"(User_id:{user_id}) A felhasználó nem található.")
        elif len(user_totp_number) != 6:
            raise UserTotpFormatError(f"(User_id:{user_id}) A TOTP kód formátuma érvénytelen.")
