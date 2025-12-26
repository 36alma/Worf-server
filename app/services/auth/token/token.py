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