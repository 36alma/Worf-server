from core import logger
from fastapi import APIRouter
from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword, UserAccessTokenCreate
app = APIRouter(prefix="/v1/auth", tags=["Auth"])
from services.auth import Auth
class Auth_Api():
    def __init__(self) -> None:
        self.__registerRouter__()
        logger.debug(True,"Auth_Api initialized")
        self.AUTH = Auth()
    def __registerRouter__(self):
        @app.post("/login")
        def login(user:UserLogin): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.login_user(user=user)
        @app.post("/register") # pyright: ignore[reportUnusedFunction]
        def register(user:User): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.create_user(user=user)
        @app.post("/forget-password") 
        def forget_password(user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.forget_password(user)
        @app.post("/reset-password/{user.token}") 
        def reset_password(user:UserResetPassword): # pyright: ignore[reportUnusedFunction]
            return self.AUTH.reset_password(user=user)
        @app.post("/token")
        def token(user: UserAccessTokenCreate): # pyright: ignore[reportUnusedFunction]
            return "NONE"
    
auth = Auth_Api()
