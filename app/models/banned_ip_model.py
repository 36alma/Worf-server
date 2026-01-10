from db.base import Base
from sqlalchemy import UUID, String, TIMESTAMP, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import datetime
from core import config
from typing import TYPE_CHECKING,Optional
if TYPE_CHECKING:
    from models.user_model import User
class BannedIP(Base):
    __tablename__ = "banned_ips"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, nullable=False, default=uuid6.uuid7)
    id_address: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    expires_at: Mapped[float|None] = mapped_column(TIMESTAMP, nullable=True, default=None)
    reason: Mapped[str|None] = mapped_column(String(255), nullable=False, default=None)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unban_at: Mapped[float|None] = mapped_column(TIMESTAMP, nullable=True, default=None)

    banned_by: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",ondelete="SET NULL"), nullable=True, default=None)

    user: Mapped[Optional["User"]] = relationship("User", back_populates="banned_ips", passive_deletes=True)