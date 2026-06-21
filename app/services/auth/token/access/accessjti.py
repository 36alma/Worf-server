from services.auth.auth_utils import jwttokendecoded
from core import AuthenticationError
from core.logger import redact


class AccessTokenJTI():
    def __new__(cls, ip: str, access_token: str):  # type: ignore[misc]
        payload = jwttokendecoded.JWTTokenDecoded(ip=ip, token=access_token)
        if payload and "jti" in payload:
            return payload["jti"]
        raise AuthenticationError(
            ip=ip, message=f"(ACCESS_TOKEN:{
                redact(access_token)}) A hozzáférési token érvénytelen vagy nem tartalmaz JTI-t.")  # SECURITY FIX: VULN-005
