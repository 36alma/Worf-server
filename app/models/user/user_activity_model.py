import uuid
from sqlalchemy.orm import Mapped
from db.base import Base


class UserActivity(Base):
    __tablename__ = "useractivity"

    id: Mapped[uuid.UUID]
