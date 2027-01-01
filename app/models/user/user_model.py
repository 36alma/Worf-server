import datetime
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import String, Boolean, ForeignKey, UUID, DateTime,BigInteger, BIGINT, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import relationship, Mapped, mapped_column
from db.base import Base
import uuid6
import uuid
from enum import Enum
if TYPE_CHECKING:
    from models.auth.oauth_access_tokens_model import OAuthAccessToken
    from models.auth.forget_password_tokens_model import ForgetPasswordToken
    from models.auth.oauth_refresh_tokens_model import OAuthRefreshToken
    from models.auth.devices_model import Devices
    from models.group.group_members_models import GroupMembers
    from models.permissions.role_model import Role
    from models.auth.email_verification_tokens_model import EmailVerificationTokens
    from models.security.banned_ip_model import BannedIP
    from models.security.locked_users_model import LockedUsers
    from models.auth.twofa_tokens_model import TwofaTokens
    from models.auth.multifactorauthentication_email_code_model import MultifactorAuthenticationEmailCode
    from models.calendar.personal_calendar_model import PersonalCalendar
    from models.post.post_model import Post
    from models.post.post_category import PostCategory
    from models.files.files import Files
    from models.files.folders import Folders
    from models.telegram.telegram_link_token import TelegramLinkToken
    from models.security.account_security_logs_model.account_security_logs_model import (
        AccountSecurityLogs)


class Totp_Type(Enum):
    TOTP = "TOTP"
    EMAIL = "EMAIL"


class User(Base):
    __tablename__ = 'users'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, index=True, default=uuid6.uuid7)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    role_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey('roles.id', ondelete="SET NULL"), nullable=True,)

    is_2fa_enable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    totp_type: Mapped[Totp_Type | None] = mapped_column(
        SqlEnum(Totp_Type, name="totp_type"), nullable=True, default=None)
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)

    # Az audit naplóban ez azonosítja a usert, a `users.id` sosem kerül bele.
    # Az értékét a DB adja és trigger védi (lásd az `a4d8e2f6c1b9` migrációt).
    audit_subject_id: Mapped[uuid.UUID] = mapped_column(UUID(True), nullable=False, unique=True, default=uuid.uuid4)
    # Admin általi 2FA-kikapcsolás ideje; utána egy ideig az e-mail-cím nem módosítható (fiókátvétel ellen).
    mfa_disabled_by_admin_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    # Admin jelszócsere / 2FA-kikapcsolás után: amíg nem NULL, a fiók zárolt.
    owner_confirmation_required_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    # Admin e-mail-csere ideje: utána egy ideig nincs jelszó-visszaállítás és admin jelszócsere.
    admin_email_changed_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    telegram_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, unique=True, index=True, nullable=True, default=None)

    totp_enable_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    last_login: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    storage_limit_bytes: Mapped[Optional[int]] = mapped_column(BIGINT, nullable=True, default=None)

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

    devices: Mapped[List["Devices"]] = relationship(
        argument="Devices",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True)

    twofa_tokens: Mapped[List["TwofaTokens"]] = relationship(
        argument="TwofaTokens",
        back_populates="user",
        passive_deletes=True,
        cascade="all, delete-orphan")

    telegram_tokens: Mapped[List["TelegramLinkToken"]] = relationship(
        argument="TelegramLinkToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True)

    group_members: Mapped[List["GroupMembers"]] = relationship(
        "GroupMembers",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    email_verification_tokens: Mapped[List["EmailVerificationTokens"]] = relationship(
        argument="EmailVerificationTokens",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    banned_ips: Mapped[List["BannedIP"]] = relationship(
        argument="BannedIP",
        back_populates="user",
        passive_deletes=True,
        cascade="save-update, merge"
    )
    locked_users: Mapped[List["LockedUsers"]] = relationship(
        argument="LockedUsers",
        foreign_keys="LockedUsers.user_id",
        back_populates="user",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    multifactorauthentication_email_code: Mapped[List["MultifactorAuthenticationEmailCode"]] = relationship(
        argument="MultifactorAuthenticationEmailCode",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    personal_calendar: Mapped[List["PersonalCalendar"]] = relationship(
        argument="PersonalCalendar",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    posts: Mapped[List["Post"]] = relationship(
        argument="Post",
        back_populates="author",
        foreign_keys="Post.author_id",
        passive_deletes=True,
    )
    post_category: Mapped[List["PostCategory"]] = relationship(
        argument="PostCategory",
        back_populates="created_by_user",
        passive_deletes=True,
    )
    files: Mapped[List["Files"]] = relationship(
        "Files",
        back_populates="user",
    )
    folders: Mapped[List["Folders"]] = relationship(
        "Folders",
        back_populates="owner",
    )
    # Audit-rekordok (SET NULL a user törlésekor -> nincs cascade delete, csak passive).
    account_security_logs: Mapped[List["AccountSecurityLogs"]] = relationship(
        "AccountSecurityLogs",
        back_populates="user",
        passive_deletes=True,
    )
