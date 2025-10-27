from sqlalchemy import Column, Integer, String, DateTime
from app.db.base import Base
import datetime as dt

class Permission(Base):
    __tablename__ = 'permissions'

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    created_by = Column(DateTime,nullable=False,default=dt.datetime.now())
    modified_at = Column(DateTime,nullable=True, default=None)