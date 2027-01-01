from typing import Optional, TYPE_CHECKING
from sqlalchemy import UUID, Boolean, ForeignKey, String, JSON, func, DateTime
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

    # OAuth 2.1 refresh-rotáció: a `family_id` egy rotációs láncot azonosít; egy már
    # rotált (revoked) token újbóli bemutatásakor a teljes family visszavonható
    # (reuse detection, 4. sáv). `replaced_by`/`rotated_at` az audithoz.
    # A munkamenetet lezárták (kiléptetés, jelszócsere): az ilyen token bemutatása nem lopásgyanú.
    session_ended_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True)
    family_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True)
    # OAuth 2.1: a tokent kiadó kliens (`oauth_clients.id`) — natív (nem-OAuth) refresh
    # tokeneknél None marad. A `/oauth/token` refresh_token grant ez ellen ellenőriz
    # (SECURITY: refresh token client binding), hogy egy másik kliens hitelesített
    # kérése ne válthasson be egy tőle idegen (pl. ellopott) refresh tokent.
    client_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True)
    scopes: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    replaced_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    rotated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True)

    access_token: Mapped["OAuthAccessToken"] = relationship(
        "OAuthAccessToken", back_populates="refresh_token")
    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")
