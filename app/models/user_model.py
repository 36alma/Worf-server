import datetime
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Boolean, ForeignKey, UUID, TIMESTAMP, Integer
from sqlalchemy.orm import relationship, Mapped, mapped_column
from db.base import Base
import uuid
from core.config import config

if TYPE_CHECKING:
    from models.role_model import Role

if TYPE_CHECKING:
    from models.oauth_access_tokens_model import OAuthAccessToken
    from models.forget_password_tokens_model import ForgetPasswordToken

class User(Base):
    __tablename__ = 'users'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    role_id: Mapped[Optional[str]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('roles.id', ondelete="SET NULL"),
        nullable=True,
    )
    telegram_id: Mapped[Optional[int]] = mapped_column(Integer, unique=True, index=True, nullable=True)
    last_login: Mapped[Optional[datetime.datetime]] = mapped_column(TIMESTAMP, nullable=True, default=None)
    created_by: Mapped[datetime.datetime] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ))
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(TIMESTAMP, nullable=True, default=None)

    role: Mapped[Optional["Role"]] = relationship("Role", back_populates="users")
    oauth_access_tokens: Mapped[List["OAuthAccessToken"]] = relationship(
        "OAuthAccessToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    forget_password_tokens: Mapped[List["ForgetPasswordToken"]] = relationship(
        "ForgetPasswordToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    telegram_tokens = relationship("TelegramLinkToken", back_populates="user")
