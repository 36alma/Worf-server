from services.auth.auth_utils import jwttokendecoded
from core import AuthenticationError
from uuid import UUID
class AccessTokenUserID():
    def __new__(cls,ip:str,access_token:str):
        payload = jwttokendecoded.JWTTokenDecoded(ip=ip,token=access_token)
        if payload and "user_id" in payload:
            try:
                return UUID(payload["user_id"])
            except (ValueError, TypeError):
                raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{access_token}) A hozzáférési token user_id mezője érvénytelen.")
        raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{access_token}) A hozzáférési token érvénytelen vagy nem tartalmaz user_id-t.")
