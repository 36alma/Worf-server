from services.auth.token.access import AccessTokenCreate
from services.auth.token.refresh import RefreshTokenCreate
from schemas.IN import UserTokenCreate
class Token():
    def __init__(self,user:UserTokenCreate) -> None:
        self.user = user

    def __call__(self) ->dict[str,str]:
        return {"access_token":self.access_token,"refresh_token":self.refresh_token}


    def __check_access_token(self) -> bool:
        if self.user.access_token:
            return True
        else:
            return False