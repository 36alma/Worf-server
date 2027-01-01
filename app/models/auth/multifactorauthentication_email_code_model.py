from db.base import Base
from sqlalchemy import String, Boolean, UUID, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid6
import datetime
import uuid
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.user.user_model import User


def _default_expiry() -> datetime.datetime:
    # Késleltetett import: a modellek betöltése ne kérje az app titkait (a migrációs konténer nem kapja meg őket).
    from core import config
    return datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)


class MultifactorAuthenticationEmailCode(Base):
    __tablename__ = "multifactorauthentication_email_code"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True),
        nullable=False,
        default=_default_expiry,
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    used_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=True, default=None)

    user: Mapped["User"] = relationship(
        "User", back_populates="multifactorauthentication_email_code")
