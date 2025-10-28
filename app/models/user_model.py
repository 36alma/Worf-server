from sqlalchemy import Column, String, Boolean, ForeignKey, UUID, TIMESTAMP
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid
import datetime as dt
from app.core.core import config

class User(Base):
    __tablename__ = 'users'

    id = Column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=True)
    password = Column(String,nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    role_id = Column(UUID(as_uuid=True),ForeignKey('roles.id'),ondelete="SET NULL", nullable=True)
    last_login = Column(TIMESTAMP,nullable=True,default=None)
    created_by = Column(TIMESTAMP, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at = Column(TIMESTAMP, nullable=True, default=None)

    role = relationship("Role", back_populates="users")
    oauth_access_tokens = relationship(
        "OAuthAccessToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
