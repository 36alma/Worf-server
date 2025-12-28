from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column,relationship
from sqlalchemy import UUID, ForeignKey, TIMESTAMP, String, Boolean
import uuid
import datetime
from core import config
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.user_model import User
class EmailVerificationTokens(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(String(255), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[float|None] = mapped_column(TIMESTAMP, nullable=True, default=None)
    expires_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False)
    used_at: Mapped[float|None] = mapped_column(TIMESTAMP, nullable=True, default=None)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    updated_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())

    user: Mapped["User"] = relationship("User", back_populates="email_verification_tokens")