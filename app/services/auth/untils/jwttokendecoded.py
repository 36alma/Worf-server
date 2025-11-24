import jwt 
from core import logger,config
class JWTTokenDecoded():
    """Objektum, amely a JWT token érvényességét ellenőrzi."""
    def __new__(cls,token:str|bytes):
        try:
            decode = jwt.decode(jwt=token,key=config.AUTH_JWT_SECRET,algorithms=[config.AUTH_JWT_ALGORITHM])
            print(decode)
            return True
        except jwt.ExpiredSignatureError:
            logger.auth("JWTTokenDecoded",f"[{token}] A token lejárt ")
            return False
        except jwt.InvalidTokenError:
            logger.auth("JWTTokenDecoded",f"[{token}] Érvénytelen token!")
            return False
