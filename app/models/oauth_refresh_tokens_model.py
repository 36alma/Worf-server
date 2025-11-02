import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import UUID, Boolean, TIMESTAMP, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import uuid

if TYPE_CHECKING:
    from app.models.oauth_access_tokens_model import OAuthAccessToken

class OAuthRefreshToken(Base):
    __tablename__ = "oauth_refresh_tokens"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    access_token_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("oauth_access_tokens.id", ondelete="CASCADE"), nullable=False, unique=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(TIMESTAMP, nullable=False)

    access_token: Mapped["OAuthAccessToken"] = relationship("OAuthAccessToken", back_populates="refresh_token")
