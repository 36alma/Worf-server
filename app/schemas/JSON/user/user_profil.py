from datetime import datetime
from typing import Optional
from models.user_model import Totp_Type
class UserProfil():
    def __init__(self,*,
    username:str,
    email:str,
    is_2fa_enable:bool,
    email_verified:bool,
    created_at:datetime,
    full_name:str|None =None,
    role_name:Optional[str] = None,
    totp_type:Optional[Totp_Type] =None,
    telegram_id:Optional[int] = None,
    last_login:Optional[datetime] = None
    ) -> None:
        self.username = username
        self.email= email
        self.full_name = full_name
        self.is_2fa_enable = is_2fa_enable
        self.email_verified = email_verified
        self.role_name = role_name
        self.totp_type = totp_type
        self.telegram_id = telegram_id

    def to_dict(self):
        pass