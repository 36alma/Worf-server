from core import AuthenticationError
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
from schemas.IN import (
    CreateGroup,
    GetUserGroup,
    GetGroups,
    DeleteGroup,
    GetGroup,
    ModifyGroupBase,
    CreateAddUserToGroup,
    DeleteRemoveUserFromGroup,
    CreateGroupRole,
    GetGroupRole,
    ModifyGroupRole,
    DeleteGroupRole,
    GetAllGroupPermission,
    SetGroupRoleFixedPermission,
    CreateGroupCalendar,
    GetGroupCalendar,
    ModifyGroupCalendar,
    DeleteGroupCalendar,
    CreateGroupCalendarEvent,
    GetGroupCalendarEvent,
    ModifyGroupCalendarEvent,
    DeleteGroupCalendarEvent,
    DeleteGlobalGroupCalendarEvent,
)
from schemas.OUT import GroupCreate
app = APIRouter(prefix="/v1/group",tags=["Group"])
from services.group import Group
from services.permissions import RequiredPermissions, RequiredGroupPermissions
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
        def createuseraddtogroup(user:CreateAddUserToGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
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

        @app.post('/role/create',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.role.create')
        def creategrouprole(user:CreateGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/get',dependencies=[Depends(RateLimiter(times=80,minutes=2))])
        @RequiredGroupPermissions('group.role.get')
        def getgrouprole(user:GetGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_roles": self.GROUP.getgrouprole(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/modify',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.role.modify')
        def modifygrouprole(user:ModifyGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/delete',dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredGroupPermissions('group.role.delete')
        def deletegrouprole(user:DeleteGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/permission/get/all',dependencies=[Depends(RateLimiter(times=90,minutes=2))])
        @RequiredGroupPermissions('group.permission.get.all')
        def getallgrouppermission(user:GetAllGroupPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_permissions": self.GROUP.getallgrouppermission(ip=ip)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/permission/set/fixed',dependencies=[Depends(RateLimiter(times=25,minutes=5))])
        @RequiredGroupPermissions('group.role.permission.set.fixed')
        def setfixedpermissionforgrouprole(user:SetGroupRoleFixedPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.setfixedpermissionforgrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/create',dependencies=[Depends(RateLimiter(times=35,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def creategroupcalendar(user:CreateGroupCalendar,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/get',dependencies=[Depends(RateLimiter(times=90,minutes=2))])
        @RequiredGroupPermissions('group.calendar.read')
        def getgroupcalendar(user:GetGroupCalendar,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_calendars": self.GROUP.getgroupcalendar(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/modify',dependencies=[Depends(RateLimiter(times=35,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def modifygroupcalendar(user:ModifyGroupCalendar,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/delete',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def deletegroupcalendar(user:DeleteGroupCalendar,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/create',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        def creategroupcalendarevent(user:CreateGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/create/global',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredPermissions('group.calendar.event.global.create')
        def createglobalgroupcalendarevent(user:CreateGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroupcalendarevent(ip=ip,group=user,force_global=True)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/get',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.calendar.event.read')
        def getgroupcalendarevent(user:GetGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_calendar_events": self.GROUP.getgroupcalendarevent(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/modify',dependencies=[Depends(RateLimiter(times=45,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write',)
        def modifygroupcalendarevent(user:ModifyGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/modify/global',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredPermissions('group.calendar.event.global.modify')
        def modifyglobalgroupcalendarevent(user:ModifyGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupcalendarevent(ip=ip,group=user,force_global=True)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/delete',dependencies=[Depends(RateLimiter(times=45,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        def deletegroupcalendarevent(user:DeleteGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/delete/global',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredPermissions('group.calendar.event.global.delete')
        def deleteglobalgroupcalendarevent(user:DeleteGlobalGroupCalendarEvent,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deleteglobalgroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        
Group_Api()
