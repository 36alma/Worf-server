from sqlalchemy import Column, UUID, String, Text, Boolean, TIMESTAMP
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid
import datetime as dt
from app.core.core import config

class OAuthClient(Base):

    __tablename__ = "oauth_clients"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    secret = Column(String(255), nullable=False)
    redirect = Column(Text, nullable=False)
    personal_access_client = Column(Boolean, default=False, nullable=False)
    password_client = Column(Boolean, default=False, nullable=False)
    revoked = Column(Boolean, default=False, nullable=False)
    created_at = Column(TIMESTAMP, default=dt.datetime.now(config.Timezone_OBJ), nullable=False)

    access_tokens = relationship(
        "OAuthAccessToken",
        back_populates="client",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
