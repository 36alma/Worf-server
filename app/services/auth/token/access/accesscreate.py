
import datetime
import hashlib
from db.session import SessionLocal
from models import oauth_access_tokens_model
from utils import UsernameGet
from core import config,logger,AuthenticationError
from services.auth.untils import jticreate
from services.auth.untils import jwttokenencoded
class AccessTokenCreate():
    """
    Access token létrehozására szolgáló helper objektum.

    Példa:
        access_token = AccessTokenCreate(ip="127.0.0.1",user_id="1234567890",client_id="1234567890",scopes=["read","write"])

    Paraméterek:
        ip: A kérés IP címe.
        user_id: A felhasználó azonosítója.
        client_id: A kliens azonosítója.
        scopes: A hozzáférési határok listája.

    Visszatérési érték:
        A generált access token.

    Kivételek:
        AuthenticationError: Ha a felhasználó nem található.
        InvalidTokenError: Ha a token érvénytelen.
        InvalidTokenError: Ha a token lejárt.
        InvalidTokenError: Ha a token visszavonásra került.
        InvalidTokenError: Ha a token érvénytelen visszavonási állapot.
        InvalidTokenError: Ha a token érvénytelen lejárati állapot.
        InvalidTokenError: Ha a token érvénytelen visszavonási állapot.
    """
    def __new__(cls,ip:str,user_id: str,client_id:str,scopes:list[str],return_id:bool=False):
        username = UsernameGet(ip=ip,user_id=user_id)
        jti = jticreate.JTICreate()
        jwt = jwttokenencoded.JwtTokenEncoded(user_id,jti,minutes=30)
        exp = datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=30)
        if username is not None:
            name = cls.__createname(username=username) 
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
        if return_id:
            return {"id":new_token.id,"access_token":jwt}
        else:
            return jwt

    @classmethod
    def __createname(cls,username:str|None):
        if username != None:
            now = datetime.datetime.now(config.Timezone_OBJ)
            plain_text:bytes = str(str(now)+str(username)).encode("utf-8")
            return hashlib.sha256(plain_text).hexdigest()
