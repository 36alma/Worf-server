import datetime
import uuid
from sqlalchemy import UUID, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base


class PostRead(Base):
    """Olvasottsági jelölés: a felhasználó mikor jelölte olvasottnak a bejegyzést."""
    __tablename__ = "post_read"

    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    read_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
