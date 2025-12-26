import uuid
from core import logger,AuthenticationError
from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword,UserMultiFactorAuthentication,UserTokenCreate
from services.auth.token.access import accesscreate
from services.auth.register.register import Auth_Register_Class
from services.auth.login.login import Auth_Login_Class
from services.auth.forget_password.forget_password import Auth_Forget_Password_Class
from services.auth.reset_password.reset_password import Auth_Reset_Password_Class
from services.auth.MFA.main import MultiFactorAuthentication
from services.auth.login import login_handel
from services.auth.token.access import AccessTokenCheck, AccessTokenJTI, AccessTokenRevoked, AccessTokenUserID
from services.auth.token import Token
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
    
    def token_create(self,ip:str,user:UserTokenCreate):
        return Token(ip=ip,user=user)()
    
    def multi_factor_authentication(self,ip:str,user:UserMultiFactorAuthentication):
        multi_factor_authentication_result = MultiFactorAuthentication(ip=ip,user=user)()
        if isinstance(multi_factor_authentication_result, dict):
            if multi_factor_authentication_result.get("user_id") is not None:
                user_id = multi_factor_authentication_result.get("user_id")
                if isinstance(user_id, str):
                    auth_result = login_handel.LoginHandel(ip=ip,device_type=user.device_type,safe_device=user.safe_device,user_id=user_id,device_token=user.device_token)()
                    return auth_result
                else:
                    raise AuthenticationError(ip=ip,message=f"(USER_ID:{user_id}) A megadott felhasználó ID nem érvényes.")
            elif multi_factor_authentication_result.get("message") is not None:
                return multi_factor_authentication_result
            else:
                raise AuthenticationError(ip=ip,message=f"(MULTI_FACTOR_AUTHENTICATION_RESULT:{multi_factor_authentication_result}) A multi factor authentication result nem érvényes.")
        else:
            raise AuthenticationError(ip=ip,message=f"(TOTP_TOKEN:{user.multi_factor_token}) A TOTP nem engedélyezve.")
