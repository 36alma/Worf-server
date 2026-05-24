from core import AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
app = APIRouter(prefix="/v1/role",tags=["Role"])
from services.permissions import RequiredPermissions
from core import logger
from schemas.IN import GetAllRole
from services.role.role import Role
from utils import GetIP
class Role_API():
    def __init__(self) -> None:
        logger.info(ip=False,e="Role_API INITING")
        self.ROLE = Role()
        self._registerroute()
    
    def _registerroute(self):
        @app.get('/allroles',dependencies=[Depends(RateLimiter(times=600,minutes=5))])
        @RequiredPermissions('role.get.all.role')
        def getallrole(user:GetAllRole,request:Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if ip != None:
                return self.ROLE.getallrole(ip=ip)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
            


Role_API()
