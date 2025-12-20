import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config,InvalidTokenError,logger
class RefreshTokenRevoked():
    def __new__(cls,ip:str,refresh_token:str)->bool|None:
        with SessionLocal() as Session: 
            rft = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == refresh_token).first()
            now = datetime.datetime.now(config.Timezone_OBJ).timestamp()
            if rft:
                if rft.expires_at > now:
                    rft.revoked = True
                    Session.commit()
                    logger.auth(ip=ip,types="RefreshTokenRevoked",e=f"(USER_ID:{rft.user_id}) Refresh token visszavonva.")
                    return True
                elif rft.expires_at < now:
                    raise InvalidTokenError(ip=ip,message=f"(USER_ID:{rft.user_id}) Lejárt token: a hitelesítési folyamat nem érvényes.")
            else:
                raise InvalidTokenError(ip=ip,message=f"(TOKEN:{refresh_token}) A művelet nem hajtható végre: ismeretlen token.")

