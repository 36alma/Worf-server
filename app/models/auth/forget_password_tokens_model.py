from typing import TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, DateTime, TEXT, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import datetime
import uuid
if TYPE_CHECKING:
    from models.user.user_model import User


class ForgetPasswordToken(Base):
    __tablename__ = 'forget_password_tokens'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)

    user: Mapped["User"] = relationship(
        "User",
        back_populates="forget_password_tokens",
        passive_deletes=True)
