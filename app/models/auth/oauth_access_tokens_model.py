import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, String, TEXT, JSON, func, DateTime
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
    # CIMD (docs/oauth_cimd_migration_terv_hu.md) kliensnek nincs `oauth_clients` sora —
    # ilyenkor `client_id` NULL, és a `cimd_client_id` (lentebb) tárolja a client_id URL-t.
    # PONTOSAN az egyiknek kell kitöltve lennie (DB CHECK constraint, ld. a
    # 22f60da0c364 migrációt).
    client_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "oauth_clients.id", ondelete="CASCADE"), nullable=True)
    cimd_client_id: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # A natív belépés eszköze; frissítéskor öröklődik. OAuth kliensnél és régi tokennél üres.
    device_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True, index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)

    # OAuth 2.1: a token engedélyezett scope-jai (a pontozott permission-nevek), a resource
    # indicatorhoz (RFC 8707) kötött `audience` (aud), és opcionális `act` (on-behalf-of).
    scopes: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    audience: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    act: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    user: Mapped["User"] = relationship(
        "User",
        back_populates="oauth_access_tokens",
        passive_deletes=True)
    client: Mapped[Optional["OAuthClient"]] = relationship(
        "OAuthClient", back_populates="access_tokens")
    refresh_token: Mapped[Optional["OAuthRefreshToken"]] = relationship(
        "OAuthRefreshToken",
        back_populates="access_token",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
