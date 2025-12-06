"""
TODO ITT EGY OLYAN FÜGGVÉNY KELL MELY AZ CSINÁLJA HOGY ami azt nézi hogy jó e token vagy semm
RETURN BOOL
"""
import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config, InvalidTokenError,logger

class RefreshTokenCheck():
    def __new__(cls,ip:str,refesh_token:str)-> bool|None:
        with SessionLocal() as Session:
            now = datetime.datetime.now(config.Timezone_OBJ).timestamp()
            db_rft = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == refesh_token).first()
            if db_rft:
                if db_rft.revoked == False:
                    if db_rft.expires_at > now:
                        logger.auth(ip=ip,types="RefreshTokenCheck",e=f"(USER_ID:{db_rft.user_id}) A token létrehozva.")
                        return True
                    elif db_rft.expires_at < now:
                        raise InvalidTokenError(ip=ip,message=f"(USER_ID:{db_rft.user_id}) A token lejárt.")
                elif db_rft.revoked == True:
                    raise InvalidTokenError(ip=ip,message=f"(USER_ID:{db_rft.user_id}) A token visszavont.")
                else:
                    raise InvalidTokenError(ip=ip,message=f"(USER_ID:{db_rft.user_id}) A token érvénytelen.")
            else:
                raise InvalidTokenError(ip=ip,message=f"(TOKEN:{refesh_token}) token nem található vagy érvénytelen.")

