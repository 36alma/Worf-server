from db.session import SessionLocal
import models.security.account_security_logs_model.account_security_logs_model as AccountSecurityLogsModel
from models.security.account_security_logs_model.accountsecuritylogsaction import AccountSecurityLogsAction
from models.security.account_security_logs_model.accountsecuritylogsreason import AccountSecurityLogsReason
from models.security.account_security_logs_model.accountsecuritylogstype import AccountSecurityLogsType
from sqlalchemy.exc import SQLAlchemyError
from core.errorhandel import DatabaseRecordError
from utils import CheckUserIdExists
from enum import Enum
from uuid import UUID
from typing import Literal


class AccountSecurityLogsService():
    def __init__(self, ip: str, user_id: str, action: str, reason: str, type: str):
        self.ip = ip
        self.user_id = user_id
        self.action = action
        self.reason = reason
        self.type = type

    def __call__(self):
        self.user_id_exists = CheckUserIdExists(UUID(self.user_id))
        if self.user_id_exists:
            action = self.__check_enum(AccountSecurityLogsAction, self.action)
            if isinstance(action, Enum):
                reason = self.__check_enum(AccountSecurityLogsReason, self.reason)
                if isinstance(reason, Enum):
                    type = self.__check_enum(AccountSecurityLogsType, self.type)
                    if isinstance(type, Enum):
                        return self.__record_database(action=action, reason=reason, type=type)

    def __check_enum(self, enum: type[Enum], key: str) -> Enum | None:
        return enum.__members__.get(key)

    def __record_database(self, action: Enum, reason: Enum, type: Enum) -> Literal[True] | None:
        try:
            with SessionLocal() as Session:
                new_security_log = AccountSecurityLogsModel.AccountSecurityLogs(
                    ip_address=self.ip,
                    user_id=self.user_id,
                    action=action,
                    reason=reason,
                    type=type

                )
                Session.add(new_security_log)
                Session.commit()
                return True
        except SQLAlchemyError as e:
            raise DatabaseRecordError(ip=self.ip, message=f"{e}")
