from services.auth.auth_utils import jwttokendecoded
from core import AuthenticationError


class AccessTokenJTI():
    def __new__(cls, ip: str, access_token: str):  # type: ignore[misc]
        payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=access_token)
        if payload and "jti" in payload:
            return payload["jti"]
        raise AuthenticationError(
            message="A hozzáférési token érvénytelen vagy nem tartalmaz JTI-t.", extra={}, ip=ip)
