from core import logger,AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
from schemas.IN import CreateGroup
app = APIRouter(prefix="/v1/group",tags=["Group"])
from services.group import Group
class Group_Api():
    def __init__(self) -> None:
        self.GROUP = Group()
    def _registerRouter(self):
        @app.post('/create',dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        def creategroup(group:CreateGroup,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroup(ip=ip,group=group)
            else:
                raise AuthenticationError(ip=False,message="IP not found")