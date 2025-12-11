
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_access_tokens_model
from utils import UsernameGet
from core import config,logger,AuthenticationError
from services.auth.untils import jticreate
from services.auth.untils import jwttokenencoded
class AccessTokenCreate():
    def __new__(cls,ip:str,user_id: str,client_id:str,scopes:list[str]):
        username = UsernameGet(ip=ip,user_id=user_id)
        jti = jticreate.JTICreate()
        jwt = jwttokenencoded.JwtTokenEncoded(user_id,jti,minutes=30)
        exp = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=30)
        if username is not None:
            name = cls.__createname__(username=username) 
        else:
            raise AuthenticationError("A felhasználó nem található.")
        with SessionLocal() as Session:
            new_token = oauth_access_tokens_model.OAuthAccessToken(
            user_id=user_id,
            client_id=client_id,
            name=name,
            scopes=scopes,
            expires_at=int(exp.timestamp()),
            token=jti)
            Session.add(new_token)
            Session.commit()
        logger.auth(ip=ip,types="AccessTokenCreate",e=f"(USER_ID:{new_token.user_id}) Access token létrehozva.")
        return jwt

    @classmethod
    def __createname__(cls,username:str|None):
        if username != None:
            now = datetime.datetime.now(config.Timezone_OBJ)
            plain_text:bytes = str(str(now)+str(username)).encode("utf-8")
            return hashlib.sha256(plain_text).hexdigest()
