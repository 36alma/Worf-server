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

