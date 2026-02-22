from core import AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
from schemas.IN import CreateGroup,GetUserGroup,GetGroups,DeleteGroup,GetGroup,ModifyGroupBase,CreateAddUserToGroup,DeleteRemoveUserFromGroup
from schemas.OUT import GroupCreate
app = APIRouter(prefix="/v1/group",tags=["Group"])
from services.group import Group
from services.permissions import RequiredPermissions,RequiredGroupPermissions
class Group_Api():
    def __init__(self) -> None:
        self.GROUP = Group()
        self._registerRouter()
    def _registerRouter(self):
        @app.post('/create',response_model=GroupCreate,dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredPermissions('group.create')
        def creategroup(user:CreateGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        
        @app.post('/getusergroups',dependencies=[Depends(RateLimiter(times=50,minutes=1))])
        @RequiredPermissions('group.get.user')
        def getusergroup(user:GetUserGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"objs:":self.GROUP.getusergroups(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/getgroups',dependencies=[Depends(RateLimiter(times=70,minutes=1))])
        @RequiredPermissions('group.get.all.group')
        def getallgroup(user:GetGroups,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"groups":self.GROUP.getallgroup(ip=ip)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/delete',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.delete.group')
        def deletegroup(user:DeleteGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        """
        TODO MEGKÉNNE TERVEZNI MENNI FOG
        @app.post('/getgroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.get.group')
        def getgroup(user:GetGroup,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                pass
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        """

        @app.post('/modifygroupbase',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.modify.base')
        def modifygroupbase(user:ModifyGroupBase,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupbase(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/create/add/usertogroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.create.add.usertogroup')
        def createuseraddtogroup(user:CreateAddUserToGroup,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.createaddusertogroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/delete/remove/userfromgroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.delete.remove.userfromgroup')
        def deleteremoveuserfromgroup(user:DeleteRemoveUserFromGroup,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deleteremoveuserfromgroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")


        @app.get('/get/group/panel')
        @RequiredGroupPermissions('')
        def test():
            pass
        
Group_Api()
