from utils import GetIP
from services.role.role import Role
from schemas.IN import GetAllRole,EditRole
from core import logger
from services.permissions import RequiredPermissions
from core import AuthenticationError
from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit
app = APIRouter(prefix="/v1/role", tags=["Role"])


class Role_API():
    def __init__(self) -> None:
        logger.info(ip=False, e="Role_API INITING")
        self.ROLE = Role()
        self._registerroute()

    def _registerroute(self):
        @app.get('/allroles', dependencies=[Depends(rate_limit(600, 5))])
        @RequiredPermissions('role.get.all.role')
        def getallrole(user: GetAllRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if ip is not None:   # pyright: ignore[reportUnnecessaryComparison]
                return self.ROLE.getallrole(ip=ip)
            else:
                raise AuthenticationError(ip=False, message="IP not found")

        @app.post('/edit',dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions('role.edit.permission')
        def edit(user:EditRole,request: Request):
            ip = GetIP(request)
            if ip is not None:   # pyright: ignore[reportUnnecessaryComparison]
                return self.ROLE.getallrole(ip=ip)
            else:
                raise AuthenticationError(ip=False, message="IP not found")
Role_API()
