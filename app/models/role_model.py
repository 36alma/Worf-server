from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from app.db.base import Base
import datetime as dt

class Role(Base):
    __tablename__ = 'roles'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    user = relationship("User", back_populates="role")
    created_by = Column(DateTime,nullable=False,default=dt.datetime.now())
    modified_at = Column(DateTime,nullable=True, default=None)