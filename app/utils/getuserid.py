from uuid import UUID
from db.session import SessionLocal
from models import oauth_access_tokens_model
from services.auth.token.access import AccessTokenCheck
from services.auth.auth_utils import jwttokendecoded
from core import AuthenticationError
from core.logger import redact


class GetUserId():
    """Access tokenből felhasználói azonosítót kinyerő hívható objektum.

    Használat:
        >>> getter = GetUserId(access_token=\"<JWT>\", ip=\"1.2.3.4\")
        >>> user_id = getter()  # uuid

    Visszatérés:
        UUID | None - a tokenhez tartozó `user_id`, vagy None, ha a token ellenőrzése nem sikerül.

    Kivétel:
        AuthenticationError - érvénytelen token payload, hiányzó jti vagy nem létező hozzáférési token esetén.
    """

    def __init__(self, access_token: str, ip: str):
        self.access_token = access_token
        self.ip = ip

    def __call__(self) -> UUID | None:
        self.__check__()
        if self.token_check == True:  # pyright: ignore[reportUnnecessaryComparison]
            self.__decodejti()
            self.__getuserid()
            return self.user_id
        return None

    def __check__(self):
        self.token_check = AccessTokenCheck(ip=self.ip, access_token=self.access_token)()

    def __decodejti(self):
        decode = jwttokendecoded.JWTTokenDecoded(ip=self.ip, token=self.access_token)
        if decode:
            self.token = decode["jti"]
        else:
            raise AuthenticationError(
                ip=self.ip, message=f"(ACCESS_TOKEN:{
                    redact(
                        self.access_token)})A payload hiányzik vagy érvénytelen.")  # SECURITY FIX: VULN-005

    def __getuserid(self):
        with SessionLocal() as Session:
            db_access = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.token == self.token).first()
            if db_access:
                self.user_id = db_access.user_id
            else:
                raise AuthenticationError(
                    ip=self.ip, message="Érvénytelen munkamenet.")  # SECURITY FIX: VULN-005
