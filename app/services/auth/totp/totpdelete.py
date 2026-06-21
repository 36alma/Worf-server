from db.session import SessionLocal
from models.user.user_model import User
from core import logger, UserNotFoundError
from uuid import UUID


class TotpDelete():
    def __new__(cls, ip: str, user_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            db_user_topt = Session.query(User).filter(User.id == user_id).first()
            if db_user_topt:
                if db_user_topt.is_active == True:
                    db_user_topt.is_2fa_enable = False
                    db_user_topt.totp_type = None
                    db_user_topt.totp_secret = None
                elif db_user_topt.is_active == False:
                    logger.auth(
                        ip=ip,
                        types="TotpDelete",
                        e=f"(USER_ID:{user_id}) Inaktív felhasználónál nem törölhető a TOTP beállítás.")
                else:
                    logger.auth(
                        ip=ip,
                        types="TotpDelete",
                        e=f"(USER_ID:{user_id}) Ismeretlen felhasználói állapot, TOTP törlés megszakítva.")
            else:
                UserNotFoundError(
                    f"(USER_ID:{user_id}) Felhasználó nem található, TOTP törlés nem hajtható végre.")
