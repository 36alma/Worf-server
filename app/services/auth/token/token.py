from core import logger,AuthenticationError,InvalidTokenError
from services.auth.token.access import AccessTokenCreate,AccessTokenCheck
from services.auth.token.refresh import RefreshTokenCreate
from schemas.IN import UserTokenCreate
class Token():
    def __init__(self,ip:str,user:UserTokenCreate) -> None:
        self.user = user
        self.ip = ip

    def __call__(self) ->dict[str,str]:
            pass

        return {"access_token":self.access_token,"refresh_token":self.refresh_token}


    def __get_old_refresh_parameter(self) -> oauth_refresh_tokens_model.OAuthRefreshToken|None:
        with SessionLocal() as Session:
            old_db_refresh_token = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == self.user.refresh_token).first()
            if old_db_refresh_token:
                if old_db_refresh_token.revoked == False:
                    if old_db_refresh_token.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                        return old_db_refresh_token
                    else:
                        raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{self.user.refresh_token}) A refresh token lejárt.")
                else:
                    raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{self.user.refresh_token}) A refresh token visszavont.")
            else:
                raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{self.user.refresh_token}) A refresh token nem található.")

    def __access_token_revoked(self,db_access_token_id:str) -> bool:
        with SessionLocal() as Session:
            db_access_token = Session.query(oauth_access_tokens_model.OAuthAccessToken).filter(oauth_access_tokens_model.OAuthAccessToken.id == db_access_token_id).first()
            if db_access_token:
                if db_access_token.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                    if db_access_token.revoked == False:
                        db_access_token.revoked = True
                        logger.auth(self.ip,"AccessTokenRevoked",e=f"(REFRESH_TOKEN:{self.user.refresh_token}) A access token visszavonva.")
                        return True
                    else:
                        raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{db_access_token_id}) A access token visszavont.")
                else:
                    raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{db_access_token_id}) A access token lejárt.")
            else:
                raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{db_access_token_id}) A access token nem található.")


    def __refresh_token_revoked(self,db_refresh_token_id:str) -> bool:
        with SessionLocal() as Session:
            db_refresh_token = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == db_refresh_token_id).first()
            if db_refresh_token:
                if db_refresh_token.expires_at > datetime.datetime.now(config.Timezone_OBJ).timestamp():
                    if db_refresh_token.revoked == False:
                        db_refresh_token.revoked = True
                        Session.commit()
                        logger.auth(self.ip,"RefreshTokenRevoked",e=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token visszavonva.")
                        return True
                    else:
                        raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token visszavont.")
                else:
                    raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token lejárt.")
            else:
                raise InvalidTokenError(ip=self.ip,message=f"(REFRESH_TOKEN:{db_refresh_token_id}) A refresh token nem található.")

    def __access_token_create(self) -> dict[str,str]:
        access_token = AccessTokenCreate(ip=self.ip,user_id=self.user_id,client_id=self.user.client_id,scopes=self.user.scopes,return_id=True)
        logger.auth(self.ip,"AccessTokenCreate",e=f"(USER_ID:{self.user_id}) Access token létrehozva.")
        if isinstance(access_token, dict):
            return access_token
        else:
            raise InvalidTokenError(ip=self.ip,message=f"(ACCESS_TOKEN:{access_token}) A generált access token nem érvényes.")

    def __refresh_token_create(self) -> str:
        refresh_token = RefreshTokenCreate(ip=self.ip,user_id=self.user_id,access_token_id=self.access_token_id)
        logger.auth(self.ip,"RefreshTokenCreate",e=f"(USER_ID:{self.user_id}) Refresh token létrehozva.")
        return refresh_token
