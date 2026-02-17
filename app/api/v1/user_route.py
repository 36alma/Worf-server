from core import AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
app = APIRouter(prefix="/v1/user",tags=["User"])
from services.permissions import RequiredPermissions
from services.user.user import User as User
from schemas.IN import UserPre

class User_API():
    def __init__(self) -> None:
        self.USER = User()
        self._registerRouter()

    def _registerRouter(self):
        @app.get("/prealluser",dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredPermissions('user.get.prealluser')
        def getprealluser(user:UserPre,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.getalluseradminpanel(ip=ip)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

User_API()