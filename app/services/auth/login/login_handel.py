from schemas.IN import UserLogin
from db.session import SessionLocal
from models import user_model

class LoginHandel():
    def __new__(cls,ip:str,user:UserLogin):
        pass