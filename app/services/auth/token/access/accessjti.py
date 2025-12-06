from services.auth.untils import jwttokendecoded
from core import AuthenticationError
class AccessTokenJTI():
    def __new__(cls,access_token:str):
        payload = jwttokendecoded.JWTTokenDecoded(access_token)
        if payload and "jti" in payload:
            return payload["jti"]
        raise AuthenticationError(f"(ACCESS_TOKEN:{access_token}) A hozzáférési token érvénytelen vagy nem tartalmaz JTI-t.")
