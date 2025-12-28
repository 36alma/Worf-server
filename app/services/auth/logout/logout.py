from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from schemas.IN import UserLogout
from schemas.OUT import UserLogoutResponse
from core import logger,AuthenticationError,InvalidTokenError,UserNotFoundError,config
import datetime
from services.auth.token.access import AccessTokenRevoked
from services.auth.token.refresh import RefreshTokenRevoked
from services.auth.auth_utils import jwttokendecoded
class Auth_Logout_Class():
    def __init__(self,ip:str,user:UserLogout):
        self.ip = ip
        self.user = user
    def __call__(self):
        pass

    def __get_jti(self,access_token:str) -> str|None:
        decode = jwttokendecoded.JWTTokenDecoded(ip=self.ip,token=access_token)
        if decode:
            return decode["jti"]

    def __access_token_revoked(self,jti:str) -> bool|None:
        if AccessTokenRevoked(ip=self.ip,access_token_jti=jti)() == True:
            return True


    def __refresh_token_revoked(self,refresh_token:str) -> bool|None:
        if RefreshTokenRevoked(ip=self.ip,refresh_token=refresh_token)() == True:
            return True

    def __validated_access_token(self,jti:str) -> bool|None:
        if AccessTokenCheck(ip=self.ip,access_token=jti)() == True:
            return True

    def __validated_refresh_token(self,refresh_token:str) -> bool|None:
        if RefreshTokenCheck(ip=self.ip,refresh_token=refresh_token)() == True:
            return True