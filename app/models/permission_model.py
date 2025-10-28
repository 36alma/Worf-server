from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import relationship
from app.db.base import Base
import datetime as dt
from app.core.core import config
class Permission(Base):
    __tablename__ = 'permissions'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    created_by = Column(DateTime, nullable=False, default=dt.datetime.now(config.Timezone_OBJ))
    modified_at = Column(DateTime, nullable=True, default=None)

    role_permissions = relationship(
        "RolePermission",
        back_populates="permission",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
