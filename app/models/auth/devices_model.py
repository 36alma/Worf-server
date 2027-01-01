from typing import TYPE_CHECKING
import datetime
from sqlalchemy import Boolean, UUID, ForeignKey, String, func, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.user.user_model import User


class Devices(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False, unique=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(255), nullable=False)
    # A kliens által adott, a felhasználónak megjelenített név (a `name` a device token lenyomata).
    label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    safe_device: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ip_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_authentication: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="devices")
