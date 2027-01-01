from db.base import Base
from sqlalchemy import UUID, String, DateTime, Boolean, ForeignKey, LargeBinary, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import uuid
from typing import TYPE_CHECKING, Optional
import datetime
if TYPE_CHECKING:
    from models.user.user_model import User


class BannedIP(Base):
    __tablename__ = "banned_ips"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False, default=uuid6.uuid7)
    # nyílt IP-t nem tárolunk: lenyomat a kereséshez, titkosított másolat a vizsgálathoz
    ip_hmac: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, index=True)
    ip_sealed: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True, default=None)
    scope: Mapped[str] = mapped_column(String(8), nullable=False, default="all")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    expires_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=False, default=None)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unban_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)

    banned_by: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="SET NULL"), nullable=True, default=None)

    user: Mapped[Optional["User"]] = relationship(
        "User", back_populates="banned_ips", passive_deletes=True)
