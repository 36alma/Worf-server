from app.core.errorhandel import AuthenticationError
from models import permission_model,user_model,role_permission_model
from db.session import SessionLocal
from core import RecordNotFoundError,PermissionDeniedError,AppError
from functools import wraps
from services.auth.auth_utils import GetUserIdFromJti, JWTTokenDecoded
from typing import Any, Literal,Callable
from fastapi import Request
from schemas.IN.bearer import Bearer
class RequiredPermissions:
    def __init__(self,permission:str) -> None:
        self.permission = permission

    def __call__(self,func:Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args:Any,**kwargs:Any):
            if self.__get_parameters(kwargs) == True:
                self.__get_user_id()
                if self.jti != None and self.user_id != None:   # pyright: ignore[reportUnnecessaryComparison]
                    self.__get_user_role_id()
                    if self.user_role_id != None:   # pyright: ignore[reportUnnecessaryComparison]
                        self.__get_permission_id()
                        if self.permission_id != None:  # pyright: ignore[reportUnnecessaryComparison]
                            permission_result = self.__check_permission()
                            if permission_result == True:
                                return func(*args,**kwargs)
                            elif permission_result == False:
                                raise PermissionDeniedError(ip=self.ip,message=f"(JTI:{self.jti})")
        return wrapper

    def __check_permission(self) -> bool:
        with SessionLocal() as db:
            role_permission = db.query(role_permission_model.RolePermission).filter(
            role_permission_model.RolePermission.permission_id == self.permission_id, 
            role_permission_model.RolePermission.role_id == self.user_role_id
            ).first()
            if role_permission:
                return True
            else:
                return False
    
    def __get_user_id(self):
        self.jti = JWTTokenDecoded(self.ip,token=self.bearer)
        if self.jti:
            user_id = GetUserIdFromJti(self.ip,self.jti)()
            if isinstance(user_id,str):  # pyright: ignore[reportUnnecessaryIsInstance]
                self.user_id = user_id
        else:
            raise AppError(
                message=f"(BEARER:{self.bearer}) A JWT token hiányzik vagy érvénytelen.",
                ip=self.ip
            )

    def __get_user_role_id(self):
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active:
                    if isinstance(db_user.role_id,str):
                        self.user_role_id = db_user.role_id
                    else:
                        raise RecordNotFoundError(
                            ip=self.ip,
                            message=f"(JTI:{self.jti}) A bearer tokenhez tartozó felhasználóhoz nem tartozik szerepkör."
                        )

    def __get_permission_id(self):
        with SessionLocal() as Session:
            db_permission = Session.query(permission_model.Permission).filter(permission_model.Permission.name == self.permission).first()
            if db_permission:
                self.permission_id = db_permission.id
            else:
                raise RecordNotFoundError(
                    ip=self.ip,
                    message=f"(JTI:{self.jti}) A kért jogosultság nem található: {self.permission}."
                )

    def __get_parameters(self,kwargs:Any) -> Literal[True]|None:
        user = kwargs.get("user",None)
        request = kwargs.get("request",None)
        if isinstance(request,Request):
            ip = self.__ip_check(request)
            if isinstance(ip,str):
                self.ip = ip
                bearer = self.__safe_get(user)
                if isinstance(bearer,str):
                    self.bearer = bearer
                    return True

                
    def __ip_check(self,request:Request) -> str|None:
        ip = request.headers.get("request.client.host")
        if ip != None:
            return ip
        else:
            raise AuthenticationError(ip=False,message="IP not found")

    def __safe_get(self,obj: Bearer | dict[str, Any] | str | None) -> str | None:
        if isinstance(obj,Bearer):
            return obj.Bearer

        if isinstance(obj,dict):
            return obj.get("Bearer") or obj.get("bearer")

        if isinstance(obj,str):
            return obj

        return None
