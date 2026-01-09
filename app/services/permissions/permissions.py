from models import permission_model,user_model,role_permission_model
from db.session import SessionLocal
from core import RecordNotFoundError,PermissionDeniedError,AppError
from functools import wraps
from services.auth.auth_utils import GetUserIdFromJti, JWTTokenDecoded
class RequiredPermissions:
    def __init__(self,*permission:str,ip:str,bearer:str) -> None:
        self.permission = permission
        self.ip = ip
        self.bearer = bearer

    def __call__(self,func):

        @wraps(func)
        def wrapeer():
            self.__get_user_id()
            if self.jti != None and self.user_id != None:   # pyright: ignore[reportUnnecessaryComparison]
                self.__get_user_role_id()
                if self.user_role_id != None:   # pyright: ignore[reportUnnecessaryComparison]
                    self.__get_permission_id()
                    if self.permission_id != None:  # pyright: ignore[reportUnnecessaryComparison]
                        permission_result = self.__check_permission()
                        if permission_result == True:
                            pass
                        elif permission_result == False:
                            raise PermissionDeniedError(ip=self.ip,message=f"(JTI:{self.jti})")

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

    def __get_parameters(self,kwargs:dict[str,Any]):
        user = kwargs.get("user",None)
        request = kwargs.get("request",None)
        if isinstance(request,Request):
            ip = self.__ip_check(request)
            if isinstance(ip,str):
                self.ip = ip
                
                
    def __ip_check(self,request:Request) -> str|None:
        ip = request.headers.get("request.client.host")
        if ip != None:
            return ip
        else:
            raise AuthenticationError(ip=False,message="IP not found")