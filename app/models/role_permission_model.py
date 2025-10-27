from sqlalchemy import Column, Integer, DateTime
from sqlalchemy.orm import relationship
from app.db.base import Base
import datetime as dt

class Role_Permission(Base):
    __tablename__ = 'role_permissions'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    role_id = Column(Integer, nullable=False)
    permission_id = Column(Integer, nullable=False)
    role = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")
    created_by = Column(DateTime,nullable=False,default=dt.datetime.now())
    modified_at = Column(DateTime,nullable=True, default=None)