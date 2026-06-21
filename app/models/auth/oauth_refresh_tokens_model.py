from typing import TYPE_CHECKING
from sqlalchemy import UUID, Boolean, ForeignKey, String, func, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import datetime
import uuid
if TYPE_CHECKING:
    from models.auth.oauth_access_tokens_model import OAuthAccessToken
    from models.user.user_model import User


class OAuthRefreshToken(Base):
    __tablename__ = "oauth_refresh_tokens"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,)
    access_token_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "oauth_access_tokens.id", ondelete="CASCADE"), nullable=False, unique=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)

    access_token: Mapped["OAuthAccessToken"] = relationship(
        "OAuthAccessToken", back_populates="refresh_token")
    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")
