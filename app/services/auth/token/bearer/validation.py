from core import AuthenticationError
from schemas.IN import Bearer
from services.auth.token.access import AccessTokenCheck
class BearerValidation_Class():
    def __init__(self,bearer:Bearer,ip:str):
        self.bearer = bearer
        self.ip = ip
    def __call__(self):
        if self.bearer.Bearer:
            access_token_check = AccessTokenCheck(ip=self.ip,access_token=self.bearer.Bearer)
            if access_token_check == True: # pyright: ignore[reportUnnecessaryComparison]
                return True
        else:
            raise AuthenticationError(ip=self.ip,message=f"(ACCESS_TOKEN:{self.bearer.Bearer}) A hozzáférési token hiányzik.")