from services.auth.auth_utils import jwttokendecoded
from db.session import SessionLocal
from models import oauth_access_tokens_model
import datetime
from core import config, AuthenticationError,InvalidTokenError,logger
class AccessTokenCheck():
    """
    Access token ellenőrzése
    Paraméterek:
        ip: IP cím
        access_token: Access token
    Visszatérési érték:
        bool: True ha a access token érvényes, False ha a access token érvénytelen
    Kivételek:
        AuthenticationError: Ha a access token érvénytelen
        InvalidTokenError: Ha a access token lejárt
        InvalidTokenError: Ha a access token visszavont
        InvalidTokenError: Ha a access token nem található
    Példa:
        access_token_check = AccessTokenCheck(ip="127.0.0.1",access_token="1234567890")
        if access_token_check == True:
            print("A access token érvényes.")
        else:
            print("A access token érvénytelen.")
    """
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
                        logger.debug(True,e=f"ACCESS_CHECK ID:{db.id} EXP:{db.expires_at} ")
                        if db.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                            return True
                        elif db.expires_at < datetime.datetime.now(config.Timezone_OBJ):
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
