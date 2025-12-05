from typing import List, Optional, TYPE_CHECKING
import datetime
from core import config
from sqlalchemy import Boolean, UUID, ForeignKey, String, TIMESTAMP, TEXT, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.oauth_refresh_tokens_model import OAuthRefreshToken
    from models.oauthclient_model import OAuthClient
    from models.user_model import User

class OAuthAccessToken(Base):
    __tablename__ = 'oauth_access_tokens'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    client_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("oauth_clients.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    scopes: Mapped[Optional[List[str]]] = mapped_column(JSON)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp(),nullable=False)
    expires_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="oauth_access_tokens", passive_deletes=True)
    client: Mapped["OAuthClient"] = relationship("OAuthClient", back_populates="access_tokens")
    refresh_token: Mapped[Optional["OAuthRefreshToken"]] = relationship(
        "OAuthRefreshToken",
        back_populates="access_token",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
