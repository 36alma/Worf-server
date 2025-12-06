from services.auth.untils import jwttokendecoded
class AccessTokenJTI():
    def __new__(cls,access_token:str):
        payload = jwttokendecoded.JWTTokenDecoded(access_token)
        if payload:
            jti = payload["jti"]
            return jti
