import jwt 
from core import logger,config
class JWTTokenDecoded():
    """Objektum, amely a JWT token érvényességét ellenőrzi."""
    def __new__(cls,token:str|bytes):
        try:
            decode = jwt.decode(jwt=token,key=config.AUTH_JWT_SECRET,algorithms=[config.AUTH_JWT_ALGORITHM])
            return decode
        except jwt.ExpiredSignatureError:
            logger.auth("JWTTokenDecoded",f"[{token}] A token lejárt ")
        except jwt.InvalidTokenError:
            logger.auth("JWTTokenDecoded",f"[{token}] Érvénytelen token!")
            
