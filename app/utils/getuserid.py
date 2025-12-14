from db.session import SessionLocal
from models import oauth_access_tokens_model
from services.auth.token.access import AccessTokenCheck
from services.auth.untils import jwttokendecoded
from core import AuthenticationError
class GetUserId():
    
    @property
    def access_token(self) -> str:
        return self.access_token

    @property
    def ip(self) -> str:
        return self.ip
    def __call__(self):
        self.__check__
        if self.token_check == True:
            self.__decodejti__()
            self.__getuserid__()
            return self.user_id
    def __check__(self):
        self.token_check = AccessTokenCheck(ip=self.ip,access_token=self.access_token)
    def __decodejti__(self):
        decode = jwttokendecoded.JWTTokenDecoded(ip=self.ip,token=self.access_token)
        if decode:
            self.token = decode["jti"]
        else:
            raise AuthenticationError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token})A payload hiányzik vagy érvénytelen.")
    def __getuserid__(self):
        with SessionLocal() as Session:
            db_access = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.token == self.token).first()
            if db_access:
                self.user_id:str = db_access.user_id
            else:
                raise AuthenticationError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.access_token}) A hozzáférési token nem található.")