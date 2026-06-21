import uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, Enum
from db.base import Base


class UserActivity(Base):
    __tablename__ = "useractivity"

    id: Mapped[uuid.UUID]
