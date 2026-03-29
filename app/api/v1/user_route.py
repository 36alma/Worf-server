from core import AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
app = APIRouter(prefix="/v1/user",tags=["User"])
from services.permissions import RequiredPermissions
from services.user.user import User as User
from schemas.IN import GetUserEditProfilAdmin, UserPre,UserEditProfileAdmin,UserEditProfil,GetUserProfil,GetUserPermission

class User_API():
    def __init__(self) -> None:
        self.USER = User()
        self._registerRouter()

    def _registerRouter(self):
        @app.get("/prealluser",dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredPermissions('user.get.prealluser')
        def getprealluser(user:UserPre,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                if user.limit:
                    return self.USER.getalluseradminpanel(ip=ip,limit=user.limit)
            else:
                raise AuthenticationError(ip=False,message="IP not found")


        @app.post('/admin/editprofile')
        @RequiredPermissions('user.post.edit.admin.userprofil')
        def posteditadminuserprofil(user:UserEditProfileAdmin,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.postadminedituserprofil(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.get('/admin/editprofile')
        @RequiredPermissions('user.get.edit.admin.userprofil')
        def geteditadminuserprofil(user:GetUserEditProfilAdmin,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.getadminedituserprofil(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/editprofile')
        @RequiredPermissions('user.post.post.userprofil')
        def postedituserprofil(user:UserEditProfil,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.postedituserprofil(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.get('/editprofile')
        @RequiredPermissions('user.post.post.userprofil')
        def getedituserprofil(user:GetUserProfil,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.getedituserprofil(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.get('/permission')
        def getuserpermission(user:GetUserPermission,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.USER.getuserpermission(ip=ip,user=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
User_API()
