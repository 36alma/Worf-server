from core import InvalidTokenError,logger
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from services.auth.token.refresh.refreshcheck import RefreshTokenCheck
class RefreshTokenUpdate():
    def __init__(self,ip:str,refresh_token:str,access_token_id:str) -> None:
        self.ip = ip
        self.refresh_token = refresh_token
        self.access_token_id = access_token_id
    def __call__(self) -> bool|None:
        if RefreshTokenCheck(ip=self.ip,refesh_token=self.refresh_token) == True:
            with SessionLocal() as Session:
                db_refresh_token = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == self.refresh_token).first()
                if db_refresh_token:
                    db_refresh_token.access_token_id = self.access_token_id
                    Session.commit()
                    logger.auth(ip=self.ip,types="RefreshTokenUpdate",e=f"(REFRESH_TOKEN:{self.refresh_token}) Refresh token frissítve.")
                    return True
                else:
                    raise InvalidTokenError(ip=self.ip,message=f"(TOKEN:{self.refresh_token}) token nem található vagy érvénytelen.")