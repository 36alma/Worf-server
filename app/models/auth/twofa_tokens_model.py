from db.base import Base
from sqlalchemy import String, Boolean, UUID, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
import datetime
import uuid6
import uuid


def _default_expiry() -> datetime.datetime:
    # Késleltetett import: a modellek betöltése ne kérje az app titkait (a migrációs konténer nem kapja meg őket).
    from core import config
    return datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)


class TwofaTokens(Base):
    __tablename__ = "twofa_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(String(255), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    used_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=True, default=None)
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True),
        nullable=False,
        default=_default_expiry,
    )

    user = relationship("User", back_populates="twofa_tokens")
