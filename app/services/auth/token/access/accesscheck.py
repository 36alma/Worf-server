from services.auth.auth_untils import jwttokendecoded
from db.session import SessionLocal
from models import oauth_access_tokens_model
import datetime
from core import config, AuthenticationError,InvalidTokenError
class AccessTokenCheck():
    def __init__(self,ip:str,access_token:str) -> None:
        self.ip = ip
        self.access_token = access_token
    def __call__(self) -> bool|None:
        payload = jwttokendecoded.JWTTokenDecoded(ip=self.ip,token=self.access_token)
        if payload:
            token = payload["jti"]
            with SessionLocal() as Session:
                db = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == token).first()
                if db:
                    if db.revoked == False:
                        if db.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                            return True
                        elif db.expires_at < datetime.datetime.now(config.Timezone_OBJ).timestamp():
                            raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) A hozzáférési token lejárt.")
                        else:
                            raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) Érvénytelen token lejárati állapot.")
                    elif db.revoked == True:
                        raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) A hozzáférési token vissza lett vonva.")
                    else:
                        raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) Érvénytelen visszavonási állapot.")
                else:
                    raise AuthenticationError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) A hozzáférési token nem található.")
        else:
            raise AuthenticationError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token})A payload hiányzik vagy érvénytelen.")
