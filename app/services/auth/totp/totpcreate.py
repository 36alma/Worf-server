import datetime
import pyotp
from db.session import SessionLocal
from models import user_model
from sqlalchemy import select
from core import config, UserNotFoundError

class TotpCreate():
    def __new__(cls,user_id:str):
        secret =  pyotp.random_base32()
        with SessionLocal() as Session:
            user = Session.scalar(select(user_model.User).where(user_model.User.id == user_id, user_model.User.is_active == True))
            if user:
                user.totp_type = user_model.TOTP_TYPE.TOTP
                user.totp_secret = secret
                user.totp_enable_at = datetime.datetime.now(config.Timezone_OBJ)
                Session.commit()
                totp = pyotp.TOTP(secret)
                uri = totp.provisioning_uri(
                    str(user.email),
                    issuer_name=config.APP_NAME
                )
                return uri
            else:
                raise UserNotFoundError(f"A(z) '{user_id}' azonosítójú aktív felhasználó nem található.")
            
