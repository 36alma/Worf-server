
from core import logger
from schemas import User,UserLogin,UserForgetPassword,UserAccessTokenCreate,UserResetPassword
from services.auth.token.access import accesscreate

class Auth():
    def __init__(self) -> None:
        logger.debug("Auth services init")
    
    def create_user(self,user:User): # pyright: ignore[reportUnusedFunction]
        pass
     
    def login_user(self, user:UserLogin): # pyright: ignore[reportUnusedFunction]
        pass
        
    def forget_password(self,user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
        pass
        
    def reset_password(self,user:UserResetPassword): # pyright: ignore[reportUnusedFunction]
        pass
    def access_token_create(self,user:UserAccessTokenCreate):
        user.Bearer