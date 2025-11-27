"""
TODO DEKORÁTOR!! AMI AZ ellenőrzini hogy jó a token
"""
from services.auth.untils import jwttokendecoded
from db.session import SessionLocal
from models import oauth_access_tokens_model
import datetime
from core import config, AuthenticationError,InvalidTokenError,AuthenticationError
class AccessTokenCheck():
    def __new__(cls,access_token:str):
        payload = jwttokendecoded.JWTTokenDecoded(access_token)
        if payload:
            token = payload["jti"]
            with SessionLocal() as Session:
                db = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == token).first()
                if db:
                    if db.revoked == False:
                        if db.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                            return True
                        elif db.expires_at < datetime.datetime.now(config.Timezone_OBJ).timestamp():
                            raise InvalidTokenError(message=f"(ACCESS_TOKEN:{access_token}) A hozzáférési token lejárt.")
                        else:
                            raise InvalidTokenError(f"(ACCESS_TOKEN:{access_token}) Érvénytelen token lejárati állapot.")
                    elif db.revoked == True:
                        raise InvalidTokenError(f"(ACCESS_TOKEN:{access_token}) A hozzáférési token vissza lett vonva.")
                    else:
                        raise InvalidTokenError(f"(ACCESS_TOKEN:{access_token}) Érvénytelen visszavonási állapot.")
                else:
                    raise AuthenticationError(f"(ACCESS_TOKEN:{access_token}) A hozzáférési token nem található.")
        else:
            raise AuthenticationError(f"(ACCESS_TOKEN:{access_token})A payload hiányzik vagy érvénytelen.")
