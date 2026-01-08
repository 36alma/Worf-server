from models import permission_model
from db.session import SessionLocal
from core import config
from functools import wraps
from services.permissions.utils.getuserroleid import GetUserRoleID
from services.auth.auth_utils import GetUserIdFromJti, JWTTokenDecoded
class RequiredPermissions:
    def __init__(self,*permission:str,ip:str,bearer:str) -> None:
        self.permission = permission
        self.ip = ip
        self.bearer = bearer

    def __call__(self,func):

        @wraps(func)
        def wrapeer():
            self.user_id = self.__get_user_id()
        
    def __check_permission(self,user):
        with SessionLocal() as db:
            permission = db.query(permission_model.Permission).filter(permission_model.Permission.name == self.permission).first()
            if permission:
                return True
            else:
                return False

    def __check_role_id(self,user):
            role_id = GetUserRoleID(self.ip,self.user_id)
            if role_id:
                return True
            else:
                return False
    
    def __get_user_id(self):
        jti = JWTTokenDecoded(self.ip,token=self.bearer)
        if jti:
            user_id = GetUserIdFromJti(self.ip,jti)()
            if isinstance(user_id,str):  # pyright: ignore[reportUnnecessaryIsInstance]
                return user_id