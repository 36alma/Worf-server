import datetime
from typing import Optional
from models.user.user_model import Totp_Type


class UserAllParameterSchemas():
    def __init__(
        self, *,
        id: str,
        username: str,
        email: str,
        is_active: bool,
        role_id: str,

        is_2fa_enable: bool,

        email_verified: bool,
        created_at: datetime.datetime,

        full_name: Optional[str] = None,
        telegram_id: Optional[int] = None,
        totp_type: Optional[Totp_Type] = None,
        last_login: Optional[datetime.datetime] = None,
        modified_at: Optional[datetime.datetime] = None,
        totp_secret: Optional[str] = None,
        totp_enable_at: Optional[datetime.datetime] = None,
        email_verified_at: Optional[datetime.datetime] = None,

        group_member_number: Optional[int] = 0,
        group_in_user: Optional[list[dict[str, str]]] = []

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

        self.group_member_number = group_member_number
        self.group_in_user = group_in_user

    def to_dict(self) -> dict[str, dict[str, str | bool | int | None]
                              | dict[str, int | list[dict[str, str]] | None]]:
        def _serialize_datetime(value: Optional[datetime.datetime]) -> Optional[str]:
            return value.isoformat() if isinstance(value, datetime.datetime) else None

        totp_type_value = self.totp_type.value if isinstance(
            # pyright: ignore[reportUnnecessaryIsInstance]
            self.totp_type, Totp_Type) else self.totp_type

        return {
            "user": {
                "id": self.id,
                "username": self.username,
                "email": self.email,
                "is_active": self.is_active,
                "role_id": self.role_id,
                "telegram_id": self.telegram_id,
                "is_2fa_enable": self.is_2fa_enable,
                "totp_type": totp_type_value,
                "email_verified": self.email_verified,
                "created_at": _serialize_datetime(self.created_at),
                "full_name": self.full_name,
                "last_login": _serialize_datetime(self.last_login),
                "modified_at": _serialize_datetime(self.modified_at),
                "totp_secret": self.totp_secret,
                "totp_enable_at": _serialize_datetime(self.totp_enable_at),
                "email_verified_at": _serialize_datetime(self.email_verified_at),
            },
            "group": {
                "group_member_number": self.group_member_number,
                "group_in_user": self.group_in_user,
            },
        }
