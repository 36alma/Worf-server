from core import logger, AppError
from fastapi import APIRouter, Request,Depends
from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword, UserTokenCreate, UserMultiFactorAuthentication, UserLogout, UserVerifyEmail,Bearer
from core import AuthenticationError
app = APIRouter(prefix="/v1/auth", tags=["Auth"])
from services.auth.auth import Auth
from schemas.OUT import AuthResponse, ForgetPasswordResponse, ResetPasswordResponse, RegisterResponse, GetNewAccessTokenResponse, MultiFactorAuthenticationEmailResponse,UserLogoutResponse
from services.auth.token.bearer import BearerValidation_Class
from fastapi_limiter.depends import RateLimiter
class Auth_Api():
    def __init__(self) -> None:
        self.__registerRouter()
        logger.debug(True,"Auth_Api initialized")
        self.AUTH = Auth()
    def __registerRouter(self):
        @app.post("/login",response_model=AuthResponse,dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        def login(user:UserLogin,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                login_result = self.AUTH.login_user(ip=ip,user=user)
                if login_result is None:
                    raise AuthenticationError(ip=ip,message="Login response was empty.")
                return login_result
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/register",response_model=RegisterResponse,dependencies=[Depends(RateLimiter(times=20,minutes=10))]) # pyright: ignore[reportUnusedFunction]
        def register(user:User,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.create_user(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/forget-password",response_model=ForgetPasswordResponse,dependencies=[Depends(RateLimiter(times=20,minutes=5))]) 
        def forget_password(user:UserForgetPassword,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.forget_password(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/reset-password",response_model=ResetPasswordResponse,dependencies=[Depends(RateLimiter(times=20,minutes=5))]) 
        def reset_password(user:UserResetPassword,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.reset_password(ip=ip,user=user,reset_token=user.reset_token)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/token",response_model=GetNewAccessTokenResponse,dependencies=[Depends(RateLimiter(times=10,minutes=1))])
        def token(user: UserTokenCreate,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.token_create(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        @app.post("/multi-factor-authentication",response_model=AuthResponse|MultiFactorAuthenticationEmailResponse,dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        def multi_factor_authentication(user: UserMultiFactorAuthentication,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.multi_factor_authentication(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
            
        @app.post("/logout",response_model=UserLogoutResponse,dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        def logout(user: UserLogout,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.logout(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post("/verify-email/{email_verification_token}",dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        def verify_email(user: UserVerifyEmail,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.AUTH.verify_email(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post("/send-email-verification",dependencies=[Depends(RateLimiter(times=10,minutes=5))])
        def send_email_verification(bearer: Bearer,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                if BearerValidation_Class(bearer=bearer,ip=ip)() == True:
                    email_send_result = self.AUTH.send_email_verification(ip=ip,bearer=bearer)
                    if isinstance(email_send_result,dict):
                        return email_send_result
                    raise AppError(ip=ip,message="Email megerősítő levél küldése sikertelen.")
            else:
                raise AuthenticationError(ip=False,message="IP not found")

auth = Auth_Api()
