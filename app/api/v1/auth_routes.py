from core import logger
from fastapi import APIRouter
from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword, UserAccessTokenCreate
app = APIRouter(prefix="/v1/auth", tags=["Auth"])
from services.auth import Auth
from schemas.OUT import AuthResponse, ForgetPasswordResponse, ResetPasswordResponse, RegisterResponse, GetNewAccessTokenResponse
class Auth_Api():
    def __init__(self) -> None:
        self.__registerRouter()
        logger.debug(True,"Auth_Api initialized")
        self.AUTH = Auth()
    def __registerRouter(self):
        @app.post("/login",response_model=AuthResponse)
        def login(user:UserLogin): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.login_user(user=user)
        @app.post("/register",response_model=RegisterResponse) # pyright: ignore[reportUnusedFunction]
        def register(user:User): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.create_user(user=user)
        @app.post("/forget-password",response_model=ForgetPasswordResponse) 
        def forget_password(user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.forget_password(user)
        @app.post("/reset-password/{user.token}",response_model=ResetPasswordResponse) 
        def reset_password(user:UserResetPassword): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.reset_password(user=user)
        @app.post("/token",response_model=GetNewAccessTokenResponse)
        def token(user: UserAccessTokenCreate): # pyright: ignore[reportUnusedFunction]
            return "NONE"
    
auth = Auth_Api()
