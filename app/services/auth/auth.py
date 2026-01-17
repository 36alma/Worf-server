from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword,UserMultiFactorAuthentication,UserTokenCreate,UserLogout,Bearer
from core import logger
from services.auth.register.register import Auth_Register_Class
from services.auth.login.login import Auth_Login_Class
from services.auth.forget_password.forget_password import Auth_Forget_Password_Class
from services.auth.reset_password.reset_password import Auth_Reset_Password_Class
from services.auth.MFA.main import MultiFactorAuthentication_Class
from services.auth.token import Token_Class
from services.auth.logout import Auth_Logout_Class
from services.auth.email_verify import EmailVerify_Class
from schemas.IN import UserVerifyEmail
from services.auth.email_verify.email_send import EmailSend_Class
from services.auth.auth_utils import GetUserIdFromJti,JWTTokenDecoded,SHACreate
from services.auth.reset_password import ResetPasswordTokenCheck
class Auth():
    def __init__(self) -> None:
        logger.debug(True,"Auth services init")
    
    def create_user(self,ip:str,user:User): # pyright: ignore[reportUnusedFunction]
        return Auth_Register_Class(ip=ip,user=user)()
     
    def login_user(self,ip:str, user:UserLogin): # pyright: ignore[reportUnusedFunction]
        return Auth_Login_Class(ip=ip,user=user)()
        
    def forget_password(self,ip:str,user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
        return Auth_Forget_Password_Class(ip=ip,user=user)()
        
    def reset_password(self,ip:str,user:UserResetPassword,reset_token:str): # pyright: ignore[reportUnusedFunction]
        return Auth_Reset_Password_Class(ip=ip,user=user,reset_token=reset_token)()
    
    def token_create(self,ip:str,user:UserTokenCreate):
        return Token_Class(ip=ip,user=user)()
    
    def multi_factor_authentication(self,ip:str,user:UserMultiFactorAuthentication):
        return MultiFactorAuthentication_Class(ip=ip,user=user)()

    def logout(self,ip:str,user:UserLogout):
        auth_logout_result = Auth_Logout_Class(ip=ip,user=user)()
        if auth_logout_result == True:
            return {"message": "Kijelentkezés sikeres."}

    def verify_email(self,ip:str,user:UserVerifyEmail):
        email_verify_result = EmailVerify_Class(ip=ip,user=user)()
        if email_verify_result == True:
            return {"message": "Az email cím megerősítése sikeres."}

    def send_email_verification(self,ip:str,bearer: Bearer) -> dict[str,str]|None:
        if isinstance(bearer.Bearer,str):
            payload = JWTTokenDecoded(ip=ip,token=bearer.Bearer)
            if payload:
                jti = payload.get("jti")
                if isinstance(jti,str):
                    user_id = str(GetUserIdFromJti(ip=ip,jti=jti)())
                    if isinstance(user_id,str):  # pyright: ignore[reportUnnecessaryIsInstance]
                        logger.debug(True,"user_id is str")
                        email_send_result = EmailSend_Class(ip=ip,user_id=user_id)()
                        logger.debug(True,f"EMAIL_SEND_RESULT: {email_send_result}")
                        if email_send_result == True:
                            return {"message": "Email megerősítő levél elküldve."}
                        if isinstance(email_send_result,dict):
                            return email_send_result


    def check_reset_token(self,ip:str,reset_token:str):
        return ResetPasswordTokenCheck(ip=ip,reset_token=SHACreate(reset_token))