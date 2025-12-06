from db.session import SessionLocal
from models import oauth_access_tokens_model
import datetime
from core import config,logger, InvalidTokenError, UserNotFoundError
class AccessTokenRevoked():
    def __new__(cls,ip:str,access_token_jti:str):
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == access_token_jti).first()
            now = datetime.datetime.now(config.Timezone_OBJ).timestamp()
            if db_access_token:
                if db_access_token.revoked == False:
                    if db_access_token.expires_at > now:
                        db_access_token.revoked = True
                        Session.commit()
                        logger.auth(ip=ip,types="AccessTokenRevoked",e=f"Access token {access_token_jti} visszavonva a(z) {db_access_token.user_id} felhasználó számára.")
                        return True
                    elif db_access_token.expires_at < now:
                        raise InvalidTokenError(ip=ip,message=f"(JTI:{access_token_jti}) A access token lejárt.")
                elif db_access_token.revoked == True:
                    raise InvalidTokenError(ip=ip,message=f"(JTI:{access_token_jti}) A access token visszavonásra került.")
                else:
                    raise InvalidTokenError(ip=ip,message=f"(JTI:{access_token_jti}) A access token érvénytelen.")
            else:
                raise UserNotFoundError(ip=ip,message=f"(JTI:{access_token_jti}) A megadott access token nem található.")
