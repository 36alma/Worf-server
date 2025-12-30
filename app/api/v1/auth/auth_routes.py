from core import logger
from fastapi import APIRouter, Request
from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword, UserTokenCreate, UserMultiFactorAuthentication, UserLogout, UserVerifyEmail,Bearer
from core import AuthenticationError
app = APIRouter(prefix="/v1/auth", tags=["Auth"])
from services.auth import Auth
from schemas.OUT import AuthResponse, ForgetPasswordResponse, ResetPasswordResponse, RegisterResponse, GetNewAccessTokenResponse, MultiFactorAuthenticationEmailResponse,UserLogoutResponse
from services.auth.token.bearer import BearerValidation_Class
class Auth_Api():
    def __init__(self) -> None:
        self.__registerRouter()
        logger.debug(True,"Auth_Api initialized")
        self.AUTH = Auth()
    def __registerRouter(self):
        @app.post("/login",response_model=AuthResponse)
        def login(user:UserLogin,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host`")
            if ip != None:
                return self.AUTH.login_user(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/register",response_model=RegisterResponse) # pyright: ignore[reportUnusedFunction]
        def register(user:User,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host`")
            if ip != None:
                return self.AUTH.create_user(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/forget-password",response_model=ForgetPasswordResponse) 
        def forget_password(user:UserForgetPassword,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host`")
            if ip != None:
                return self.AUTH.forget_password(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/reset-password",response_model=ResetPasswordResponse) 
        def reset_password(user:UserResetPassword,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host`")
            if ip != None:
                return self.AUTH.reset_password(ip=ip,user=user,reset_token=user.reset_token)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/token",response_model=GetNewAccessTokenResponse)
        def token(user: UserTokenCreate,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host")
            if ip != None:
                return self.AUTH.token_create(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/multi-factor-authentication",response_model=AuthResponse|MultiFactorAuthenticationEmailResponse)
        def multi_factor_authentication(user: UserMultiFactorAuthentication,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host")
            if ip != None:
                return self.AUTH.multi_factor_authentication(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
            
        @app.post("/logout",response_model=UserLogoutResponse)
        def logout(user: UserLogout,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host")
            if ip != None:
                return self.AUTH.logout(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post("/verify-email/{email_verification_token}")
        def verify_email(user: UserVerifyEmail,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host")
            if ip != None:
                return self.AUTH.verify_email(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post("/send-email-verification")
        def send_email_verification(bearer: Bearer,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("request.client.host")
            if ip != None:
                if BearerValidation_Class(bearer=bearer,ip=ip)() == True:
                    email_send_result = self.AUTH.send_email_verification(ip=ip,bearer=bearer)
                    if email_send_result == True:
                        return {"message": "Az email cím megerősítése sikeres."}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

auth = Auth_Api()
