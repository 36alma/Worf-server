from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.db.base import Base
import datetime as dt

class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=True)
    password = Column(String,nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    role_id = Column(Integer,ForeignKey('roles.id'),ondelete="SET NULL", nullable=True)
    last_login = Column(DateTime,nullable=True,default=None)
    created_by = Column(DateTime,nullable=False,default=dt.datetime.now())
    modified_at = Column(DateTime,nullable=True, default=None)

    role = relationship("Role", back_populates="users")
