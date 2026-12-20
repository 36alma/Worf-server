from schemas.OUT import AuthResponse, ForgetPasswordResponse, ResetPasswordResponse, RegisterResponse, GetNewAccessTokenResponse, MultiFactorAuthenticationEmailResponse, UserLogoutResponse
from utils import GetIP
from utils.rate_limiter import rate_limit
from services.auth.token.bearer import BearerValidation_Class
from services.auth.auth import Auth
from core import logger, AppError, config
from fastapi import APIRouter, Request, Depends
from schemas.IN import User, UserLogin, UserForgetPassword, UserResetPassword, UserTokenCreate, UserMultiFactorAuthentication, UserLogout, UserVerifyEmail, Bearer
from core import AuthenticationError
app = APIRouter(prefix="/v1/auth", tags=["Auth"])


class Auth_Api():
    def __init__(self) -> None:
        self.AUTH = Auth()
        self._register_auth_routes()
        self._register_mfa_routes()
        self._register_email_routes()
        logger.debug(True, {}, "Auth_Api initialized")

    def _register_auth_routes(self):
        @app.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit(20, 5))])
        def login(user: UserLogin, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            login_result = self.AUTH.login_user(ip=ip, user=user)
            if login_result is None:
                raise AuthenticationError(ip=ip, message="Login response was empty.", extra={})
            return login_result

        if config.OPEN_REGISTER == True:
            @app.post("/register", response_model=RegisterResponse,
                    dependencies=[Depends(rate_limit(20, 10))])
            def register(user: User, request: Request):  # pyright: ignore[reportUnusedFunction]
                ip = GetIP(request)
                return self.AUTH.create_user(ip=ip, user=user)

        @app.post("/forget-password", response_model=ForgetPasswordResponse,
                  dependencies=[Depends(rate_limit(20, 5))])
        def forget_password(user: UserForgetPassword, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.forget_password(ip=ip, user=user)

        @app.post("/reset-password", response_model=ResetPasswordResponse,
                  dependencies=[Depends(rate_limit(20, 5))])
        def reset_password(user: UserResetPassword, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.reset_password(ip=ip, user=user, reset_token=user.reset_token)

        @app.post("/token", response_model=GetNewAccessTokenResponse,
                  dependencies=[Depends(rate_limit(10, 1))])
        def token(user: UserTokenCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.token_create(ip=ip, user=user)

    def _register_mfa_routes(self):
        @app.post("/multi-factor-authentication", response_model=AuthResponse |
                  MultiFactorAuthenticationEmailResponse, dependencies=[Depends(rate_limit(20, 5))])
        def multi_factor_authentication(user: UserMultiFactorAuthentication, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.multi_factor_authentication(ip=ip, user=user)

        @app.post("/logout", response_model=UserLogoutResponse,
                  dependencies=[Depends(rate_limit(20, 5))])
        def logout(user: UserLogout, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.logout(ip=ip, user=user)

    def _register_email_routes(self):
        @app.post("/verify-email/{email_verification_token}",
                  dependencies=[Depends(rate_limit(20, 5))])
        def verify_email(user: UserVerifyEmail, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.AUTH.verify_email(ip=ip, user=user)

        @app.post("/send-email-verification", dependencies=[Depends(rate_limit(10, 5))])
        def send_email_verification(bearer: Bearer, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if BearerValidation_Class(bearer=bearer, ip=ip)():
                email_send_result = self.AUTH.send_email_verification(ip=ip, bearer=bearer)
                if isinstance(email_send_result, dict):
                    return email_send_result
                raise AppError(ip=ip, message="Email megerősítő levél küldése sikertelen.", extra={})


auth = Auth_Api()
