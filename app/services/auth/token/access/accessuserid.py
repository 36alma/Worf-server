from services.auth.auth_untils import jwttokendecoded
from core import AuthenticationError
class AccessTokenUserID():
    def __new__(cls,ip:str,access_token:str):
        payload = jwttokendecoded.JWTTokenDecoded(ip=ip,token=access_token)
        if payload and "user_id" in payload:
            return payload["user_id"]
        raise AuthenticationError(ip=ip,message=f"(ACCESS_TOKEN:{access_token}) A hozzáférési token érvénytelen vagy nem tartalmaz user_id-t.")

