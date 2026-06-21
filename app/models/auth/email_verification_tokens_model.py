from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, ForeignKey, DateTime, String, Boolean, func
import uuid
import datetime
from typing import TYPE_CHECKING, Optional
if TYPE_CHECKING:
    from models.user.user_model import User


class EmailVerificationTokens(Base):
    """
    Email verification tokens model

    Attributes:
        id: Email verification token ID
        user_id: User ID (Foreign key to users table)
        token: Email verification token
        used: Used flag
        revoked: Revoked flag (True if the token has been revoked)
        revoked_at: Revoked at timestamp
        expires_at: Expires at timestamp (Timestamp when the token expires)
        used_at: Used at timestamp (Timestamp when the token has been used)
        created_at: Created at timestamp (Timestamp when the token was created)
        updated_at: Updated at timestamp (Timestamp when the token was updated)
    """
    __tablename__ = "email_verification_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(String(255), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    used_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(True), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="email_verification_tokens")
