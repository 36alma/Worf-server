from sqlalchemy import Column, Boolean, UUID, ForeignKey, String, TIMESTAMP, TEXT, ARRAY
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid

class OAuthAccessToken(Base):
    __tablename__ = 'oauth_access_tokens'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("oauth_clients.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    scopes = Column(ARRAY(TEXT))
    revoked = Column(Boolean, default=False, nullable=False)
    expires_at = Column(TIMESTAMP, nullable=False)
    token = Column(TEXT, unique=True, nullable=False)

    user = relationship("User", back_populates="oauth_access_tokens", passive_deletes=True)
    client = relationship("OAuthClient", back_populates="access_tokens")
    refresh_token = relationship(
        "OAuthRefreshToken",
        back_populates="access_token",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
