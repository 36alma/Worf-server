import datetime
from typing import List, Optional, TYPE_CHECKING

from sqlalchemy import UUID, String, Text, Boolean, DateTime, JSON, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.auth.oauth_access_tokens_model import OAuthAccessToken


class OAuthClient(Base):

    __tablename__ = "oauth_clients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(True), nullable=False, unique=True)
    # SECURITY: public kliensek (token_endpoint_auth_method="none") secret nélkül léteznek.
    secret: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True)
    redirect: Mapped[str] = mapped_column(Text, nullable=False)
    personal_access_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    password_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)

    # OAuth 2.1 / DCR (RFC 7591) kliens-metaadatok. Az új OAuth-flow a `redirect_uris`
    # (regisztrált redirect URI-k listája) ellen validál pontos egyezéssel; a régi
    # egyértékű `redirect` a natív kompatibilitás miatt megmarad.
    redirect_uris: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    grant_types: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    scopes: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    token_endpoint_auth_method: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    client_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    client_id_issued_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True)
    # `private_key_jwt` (RFC 7523/7521) kliens-hitelesítéshez: a kliens regisztrált
    # publikus kulcs-készlete (inline JWK Set, {"keys": [...]}) — nincs jwks_uri
    # támogatás (SSRF elkerülése). Csak private_key_jwt kliensnél nem-NULL.
    jwks: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    access_tokens: Mapped[List["OAuthAccessToken"]] = relationship(
        "OAuthAccessToken",
        back_populates="client",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
