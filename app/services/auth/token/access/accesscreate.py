
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_access_tokens_model
from utils import usernameget
from core import config,logger
from services.auth.untils import jticreate
from services.auth.untils import jwttokenencoded
class AccessTokenCreate():

    def __init__(self,user_id: str,client_id:str,scopes:list[str]) -> None:
        self.user_id = user_id
        self.client_id = client_id
        self.scopes = scopes

    def __str__(self):
            self.username = usernameget.UsernameGet(self.user_id)
            self.jti = jticreate.JTICreate()
            self.jwt = jwttokenencoded.JwtTokenEncoded(self.user_id,self.jti,minutes=30)
            exp = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=30)
            self.name = self.__createname__()
            with SessionLocal() as Session:
                new_token = oauth_access_tokens_model.OAuthAccessToken(user_id=self.user_id,client_id=self.client_id,name=self.name,scopes=self.scopes,expires_at=int(exp.timestamp()),token=self.jti)
                Session.add(new_token)
                Session.commit()
            logger.auth(types="AccessTokenCreate",e=f"(USER_ID:{new_token.user_id}) Access token létrehozva.")
            return self.jwt
    def __createname__(self):
        if self.username != None:
            now = datetime.datetime.now(config.Timezone_OBJ)
            plain_text:bytes = str(str(now)+str(self.username)).encode("utf-8")
            return hashlib.sha256(plain_text).hexdigest()