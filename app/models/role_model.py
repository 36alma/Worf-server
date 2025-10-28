from sqlalchemy import Column,String, TIMESTAMP, UUID
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid
import datetime as dt
from app.core.core import config

class Role(Base):
    __tablename__ = 'roles'

    id = Column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    created_by = Column(TIMESTAMP, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at = Column(TIMESTAMP, nullable=True, default=None)

    users = relationship("User", back_populates="role", passive_deletes=True)
    role_permissions = relationship(
        "RolePermission",
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
