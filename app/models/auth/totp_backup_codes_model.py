"""2FA tartalék kódok. A 2FA bármilyen módosítása (ki-be kapcsolás, új titok) törli őket."""
import datetime
import uuid
from typing import Any, Optional

import uuid6
from sqlalchemy import UUID, DateTime, ForeignKey, String, UniqueConstraint, delete, event, func, inspect
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base
from models.user.user_model import User


class TotpBackupCode(Base):
    __tablename__ = "totp_backup_codes"
    __table_args__ = (UniqueConstraint("user_id", "selector", name="uq_totp_backup_codes_user_selector"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    selector: Mapped[str] = mapped_column(String(4), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), default=func.now(), nullable=False)
    used_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), nullable=True)


def _drop_codes_on_mfa_change(_mapper: Any, connection: Any, target: User) -> None:
    attributes = inspect(target).attrs
    if any(attributes[name].history.has_changes() for name in ("is_2fa_enable", "totp_type", "totp_secret")):
        connection.execute(delete(TotpBackupCode).where(TotpBackupCode.user_id == target.id))


event.listen(User, "after_update", _drop_codes_on_mfa_change)
