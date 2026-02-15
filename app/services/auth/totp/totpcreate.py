import datetime
import pyotp
from db.session import SessionLocal
from models import user_model
from sqlalchemy import select
from core import config, UserNotFoundError,logger
from uuid import UUID

class TotpCreate():
    def __new__(cls,ip:str,user_id:UUID):
        secret =  pyotp.random_base32()
        with SessionLocal() as Session:
            user = Session.scalar(select(user_model.User).where(user_model.User.id == user_id, user_model.User.is_active == True))
            if user:
                user.totp_type = user_model.Totp_Type.TOTP
                user.totp_secret = secret
                user.totp_enable_at = datetime.datetime.now(config.Timezone_OBJ)
                user.is_2fa_enable = True
                Session.commit()
                totp = pyotp.TOTP(secret)
                uri = totp.provisioning_uri(
                    str(user.email),
                    issuer_name=config.APP_NAME
                )
                logger.auth(ip=ip,types="TotpCreate",e=f"(USER_ID:{user.id}) TOTP generálva és a kétfaktoros hitelesítés engedélyezve.")
                return uri
            else:
                raise UserNotFoundError(f"A(z) '{user_id}' azonosítójú aktív felhasználó nem található.")
