from models import permission_model
from db.session import SessionLocal
from core import config
from functools import wraps
class RequiredPermissions:
    def __init__(self,*permission:str) -> None:
        self.permission = permission

    def __call__(self,func):

            
        
    def check_permission(self):
        with SessionLocal() as db:
            permission = db.query(permission_model.Permission).filter(permission_model.Permission.name == self.permission).first()
            if permission:
                return True
            else:
                return False
