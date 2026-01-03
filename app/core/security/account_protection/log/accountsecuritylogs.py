from db.session import SessionLocal
import models.account_security_logs_model.account_security_logs_model as AccountSecurityLogsModel
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError
class AccountSecurityLogsService():
    def __init__(self,ip:str,user_id:str,action:AccountSecurityLogsModel.AccountSecurityLogsAction,reason:AccountSecurityLogsModel.AccountSecurityLogsReason,type:AccountSecurityLogsModel.AccountSecurityLogsType):
        self.ip = ip
        self.user_id = user_id
        self.action = action
        self.reason = reason
        self.type = type

    def create_account_security_logs(self):
        try:
            with SessionLocal() as Session:
                new_account_security_logs = AccountSecurityLogsModel.AccountSecurityLogs(
                    ip=self.ip,
                    user_id=self.user_id,
                    action=self.action,
                    reason=self.reason,
                    type=self.type
                )
                Session.add(new_account_security_logs)
                Session.commit()
                Session.refresh(new_account_security_logs)
                return
        except SQLAlchemyError as e:
            raise DatabaseError(message=f"Adatbázis hiba: {e}",ip=self.ip)