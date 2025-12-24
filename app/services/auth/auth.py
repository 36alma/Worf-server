from core import logger,AuthenticationError
from schemas.IN import User,UserLogin,UserForgetPassword,UserAccessTokenCreate,UserResetPassword,UserMultiFactorAuthentication
from services.auth.token.access import accesscreate
from services.auth.register.register import Auth_Register_Class
from services.auth.login.login import Auth_Login_Class
from services.auth.forget_password.forget_password import Auth_Forget_Password_Class
from services.auth.reset_password.reset_password import Auth_Reset_Password_Class
from services.auth.MFA.main import MultiFactorAuthentication
class Auth():
    def __init__(self) -> None:
        logger.debug(True,"Auth services init")
    
    def create_user(self,ip:str,user:User): # pyright: ignore[reportUnusedFunction]
        return Auth_Register_Class(ip=ip,user=user)
     
    def login_user(self,ip:str, user:UserLogin): # pyright: ignore[reportUnusedFunction]
        return Auth_Login_Class(ip=ip,user=user)
        
    def forget_password(self,ip:str,user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
        return Auth_Forget_Password_Class(ip=ip,user=user)
        
    def reset_password(self,ip:str,user:UserResetPassword): # pyright: ignore[reportUnusedFunction]
        return Auth_Reset_Password_Class(ip=ip,user=user)
    
    def access_token_create(self,ip:str,user:UserAccessTokenCreate):
        return 

    def multi_factor_authentication(self,ip:str,user:UserMultiFactorAuthentication):
        if MultiFactorAuthentication(ip=ip,user=user)() == True:
            pass
        else:
            raise AuthenticationError(ip=ip,message=f"(TOTP_TOKEN:{user.multi_factor_token}) A TOTP nem engedélyezve.")