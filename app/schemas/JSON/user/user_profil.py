from datetime import datetime
from typing import Optional
from models.user.user_model import Totp_Type


class UserProfil():
    def __init__(self, *,
                 username: str,
                 email: str,
                 is_2fa_enable: bool,
                 email_verified: bool,
                 created_at: datetime,
                 full_name: str | None = None,
                 is_active: bool = False,
                 role_name: Optional[str] = None,
                 totp_type: Optional[Totp_Type] = None,
                 telegram_id: Optional[int] = None,
                 last_login: Optional[datetime] = None
                 ) -> None:
        self.username = username
        self.email = email
        self.full_name = full_name
        self.is_2fa_enable = is_2fa_enable
        self.email_verified = email_verified
        self.role_name = role_name
        self.totp_type = totp_type
        self.telegram_id = telegram_id
        self.created_at = created_at
        self.last_login = last_login
        self.is_active = is_active

    def to_dict(self):
        totp_type_value = self.totp_type.value if isinstance(
            self.totp_type, Totp_Type) else self.totp_type
        return {
            "username": self.username,
            "email": self.email,
            "full_name": self.full_name,
            "is_2fa_enable": self.is_2fa_enable,
            "is_active": self.is_active,
            "email_verified": self.email_verified,
            "role_name": self.role_name,
            "totp_type": totp_type_value,
            "telegram_id": self.telegram_id,
            "created_at": self.created_at.isoformat(),
            "last_login": self.last_login.isoformat() if isinstance(self.last_login, datetime) else None,
        }
