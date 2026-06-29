from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, UUID, DateTime, Boolean, ForeignKey, func
from db.base import Base
import uuid
import datetime


class TelegramLinkToken(Base):
    __tablename__ = 'telegram_link_tokens'

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    token: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="telegram_tokens")
