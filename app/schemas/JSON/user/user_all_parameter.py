import datetime
from typing import Optional
from uuid import UUID

from models.user_model import Totp_Type
class UserAllParameterSchemas():
    def __init__(
        self,
        id:str,
        username:str,
        email:str,
        is_active:bool,
        role_id:str,
        telegram_id:int,
        is_2fa_enable:bool,
        totp_type:Totp_Type,
        email_verified: bool,
        created_at:datetime.datetime,

        full_name:Optional[str]=None,
        last_login:Optional[datetime.datetime]=None,
        modified_at:Optional[datetime.datetime]=None,
        totp_secret:Optional[str] = None,
        totp_enable_at:Optional[datetime.datetime] = None,
        email_verified_at:Optional[datetime.datetime] = None,

        group_member_number:Optional[int] = 0,
        group_in_user:Optional[list[dict[str,str]]] = []
        
        ) -> None:
        self.id = id
        self.username = username
        self.email = email
        self.is_active = is_active
        self.role_id = role_id
        self.telegram_id = telegram_id
        self.is_2fa_enable = is_2fa_enable
        self.totp_type = totp_type
        self.email_verified = email_verified
        self.created_at = created_at
        self.full_name = full_name
        self.last_login = last_login
        self.modified_at = modified_at
        self.totp_secret = totp_secret
        self.totp_enable_at = totp_enable_at
        self.email_verified_at = email_verified_at


    def to_dict(self):
        return {
            "user": {"":""},
            "group": {"",""}
        }