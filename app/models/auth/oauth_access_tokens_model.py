import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, String, TEXT, func, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.auth.oauth_refresh_tokens_model import OAuthRefreshToken
    from models.auth.oauthclient_model import OAuthClient
    from models.user.user_model import User


class OAuthAccessToken(Base):
    __tablename__ = 'oauth_access_tokens'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "oauth_clients.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)

    user: Mapped["User"] = relationship(
        "User",
        back_populates="oauth_access_tokens",
        passive_deletes=True)
    client: Mapped["OAuthClient"] = relationship("OAuthClient", back_populates="access_tokens")
    refresh_token: Mapped[Optional["OAuthRefreshToken"]] = relationship(
        "OAuthRefreshToken",
        back_populates="access_token",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
