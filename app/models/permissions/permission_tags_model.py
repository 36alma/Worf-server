from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import DateTime, UUID, String, func
import uuid6
import uuid
import datetime


class PermissionTagModel(Base):
    __tablename__ = "permission_tags"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True, default=uuid6.uuid7)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(255), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    modified_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=True, default=None)
