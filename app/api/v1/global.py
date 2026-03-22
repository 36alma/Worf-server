from fastapi import APIRouter,Request,Depends
from fastapi_limiter.depends import RateLimiter
app = APIRouter(prefix="/v1/global",tags=["Global"],dependencies=[Depends(RateLimiter(times=200,minutes=5))])

from services.group import Group
from services.permissions import RequiredPermissions
from schemas.IN import (
    CreateGroupCalendarEvent,
    ModifyGroupCalendarEvent,
    DeleteGlobalGroupCalendarEvent
)
from core import AuthenticationError
class Global_Api():
    def __init__(self):
        pass
    def _register_api_routes(self):
        @app.post('/calendar/event/create')
        @RequiredPermissions('global.calendar.event.create')
        def createglobalgroupcalendarevent(user:CreateGroupCalendarEvent,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return Group().creategroupcalendarevent(ip=ip,group=user,force_global=True)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/modify')
        @RequiredPermissions('global.calendar.event.modify')
        def modifyglobalgroupcalendarevent(user:ModifyGroupCalendarEvent,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return Group().modifygroupcalendarevent(ip=ip,group=user,force_global=True)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/delete')
        @RequiredPermissions('global.calendar.event.delete')
        def deleteglobalgroupcalendarevent(user:DeleteGlobalGroupCalendarEvent,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return Group().deleteglobalgroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        

        