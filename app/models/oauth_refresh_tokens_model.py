from sqlalchemy import Column, UUID, Boolean, TIMESTAMP, ForeignKey
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid

class OAuthRefreshToken(Base):
    __tablename__ = "oauth_refresh_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    access_token_id = Column(UUID(as_uuid=True),ForeignKey("oauth_access_tokens.id", ondelete="CASCADE"),nullable=False,unique=True)
    revoked = Column(Boolean, default=False, nullable=False)
    expires_at = Column(TIMESTAMP, nullable=False)

    access_token = relationship("OAuthAccessToken", back_populates="refresh_token")
