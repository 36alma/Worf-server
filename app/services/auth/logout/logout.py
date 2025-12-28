from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from schemas.IN import UserLogout
from schemas.OUT import UserLogoutResponse
from core import logger,AuthenticationError,InvalidTokenError,UserNotFoundError,config
import datetime
class Auth_Logout_Class():
    def __init__(self,ip:str,user:UserLogout):
        self.ip = ip
        self.user = user
    def __call__(self):
        pass
