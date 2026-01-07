from models import permission_model
from db.session import SessionLocal
from core import config
from functools import wraps
class RequiredPermissions:
    def __init__(self,*permission:str) -> None:
        self.permission = permission

    def __call__(self,func):

        @wraps(func)
        def wrapper(*args,**kwargs):
            user = kwargs.get("user")
            if self.check_permission(user):
                return func(*args,**kwargs)
            else:
                return {"error":"permission denied"}
        
    def check_permission(self,user):
        with SessionLocal() as db:
            permission = db.query(permission_model.Permission).filter(permission_model.Permission.name == self.permission).first()
            if permission:
                return True
            else:
                return False
