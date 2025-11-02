import datetime as dt
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, TIMESTAMP, TEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import uuid

if TYPE_CHECKING:
    from app.models.user_model import User

class ForgetPasswordToken(Base):
    __tablename__ = 'forget_password_tokens'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(TIMESTAMP, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="forget_password_tokens", passive_deletes=True)
