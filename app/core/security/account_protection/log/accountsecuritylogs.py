from db.session import SessionLocal
import models.account_security_logs_model.account_security_logs_model as AccountSecurityLogsModel
from models.account_security_logs_model.accountsecuritylogsaction import AccountSecurityLogsAction
from models.account_security_logs_model.accountsecuritylogsreason import AccountSecurityLogsReason
from models.account_security_logs_model.accountsecuritylogstype import AccountSecurityLogsType
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError
from utils import CheckUserIdExists
from enum import Enum
class AccountSecurityLogsService():
    def __init__(self,ip:str,user_id:str,action:str,reason:str,type:str):
        self.ip = ip
        self.user_id = user_id
        self.action = action
        self.reason = reason
        self.type = type

    def __call__(self):
        self.user_id_exists = CheckUserIdExists(self.user_id)
        if self.user_id_exists == True:
            action = self.__check_enum(AccountSecurityLogsAction,self.action)
            if action:
                reason = self.__check_enum(AccountSecurityLogsReason,self.reason)
                if reason:
                    type = self.__check_enum(AccountSecurityLogsType,self.type)
                    if type:
                        pass
    
    def __check_enum(self,enum:type[Enum],key:str) -> Enum|None:
        return enum.__members__.get(key)
        