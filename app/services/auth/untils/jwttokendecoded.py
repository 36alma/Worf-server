import jwt 
from core import logger,config
class JWTTokenDecoded():
    """Objektum, amely a JWT token érvényességét ellenőrzi."""
    def __new__(cls,ip:str,token:str|bytes):
        try:
            decode = jwt.decode(jwt=token,key=config.AUTH_JWT_SECRET,algorithms=[config.AUTH_JWT_ALGORITHM])
            return decode
        except jwt.ExpiredSignatureError:
            logger.auth(ip=ip,types="JWTTokenDecoded",e=f"[{token}] A token lejárt ")
        except jwt.InvalidTokenError:
            logger.auth(ip=ip,types="JWTTokenDecoded",e=f"[{token}] Érvénytelen token!")
            
