import datetime
from re import I
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Boolean, ForeignKey, UUID, TIMESTAMP, Integer
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import relationship, Mapped, mapped_column
from db.base import Base
from core import config
import uuid
from enum import Enum

from models.devices_model import Devices

if TYPE_CHECKING:
    from models.role_model import Role

if TYPE_CHECKING:
    from models.oauth_access_tokens_model import OAuthAccessToken
    from models.forget_password_tokens_model import ForgetPasswordToken
    from models.oauth_refresh_tokens_model import OAuthRefreshToken
    from models.devices_model import Devices
class TOTP_TYPE(Enum):
    TOTP = "totp"
    EMAIL = "email"
class User(Base):
    __tablename__ = 'users'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    role_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=True),ForeignKey('roles.id', ondelete="SET NULL"),nullable=True,)
    
    is_2fa_enable:Mapped[Optional[bool]] = mapped_column(Boolean, nullable=False, default=False)
    totp_type:Mapped[TOTP_TYPE] = mapped_column(SqlEnum(TOTP_TYPE, name="totp_type"), nullable=True, default=None)
    totp_secret:Mapped[str] = mapped_column(String(255),nullable=True,default=None)
    
    telegram_id: Mapped[Optional[int]] = mapped_column(Integer, unique=True, index=True, nullable=True)
    
    totp_enable_at: Mapped[Optional[datetime.datetime]] = mapped_column(TIMESTAMP,nullable=True, default=None)
    last_login: Mapped[Optional[datetime.datetime]] = mapped_column(TIMESTAMP, nullable=True, default=None)
    created_by: Mapped[datetime.datetime] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ))
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(TIMESTAMP, nullable=True, default=None)

    role: Mapped[Optional["Role"]] = relationship("Role", back_populates="users")
    oauth_access_tokens: Mapped[List["OAuthAccessToken"]] = relationship(
        argument="OAuthAccessToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    forget_password_tokens: Mapped[List["ForgetPasswordToken"]] = relationship(
        argument="ForgetPasswordToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    refresh_tokens: Mapped[List["OAuthRefreshToken"]] = relationship(
        argument="OAuthRefreshToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True)
    
    devices:Mapped[List[Devices]] = relationship(
        argument=Devices,
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True)

    telegram_tokens = relationship(argument="TelegramLinkToken", back_populates="user")
