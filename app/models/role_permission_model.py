from sqlalchemy import Column, ForeignKey, Integer, UUID, TIMESTAMP
from sqlalchemy.orm import relationship
from app.db.base import Base
import datetime as dt
from app.core.core import config

class RolePermission(Base):
    __tablename__ = 'role_permissions'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    role_id = Column(UUID(as_uuid=True), ForeignKey('roles.id', ondelete="CASCADE"), nullable=False)
    permission_id = Column(Integer, ForeignKey('permissions.id', ondelete="CASCADE"), nullable=False)
    created_by = Column(TIMESTAMP, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at = Column(TIMESTAMP, nullable=True, default=None)

    role = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")
