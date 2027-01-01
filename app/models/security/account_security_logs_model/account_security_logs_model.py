from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, ForeignKey, TIMESTAMP, String, Enum, func
import uuid6
from typing import TYPE_CHECKING
from models.security.account_security_logs_model.accountsecuritylogsreason import AccountSecurityLogsReason
from models.security.account_security_logs_model.accountsecuritylogsaction import AccountSecurityLogsAction
from models.security.account_security_logs_model.accountsecuritylogstype import AccountSecurityLogsType
if TYPE_CHECKING:
    from models.user.user_model import User


class AccountSecurityLogs(Base):
    __tablename__ = "account_security_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[str | None] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "users.id", ondelete="SET NULL"), nullable=True, default=None)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=func.now())
    ip_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reason: Mapped[AccountSecurityLogsReason] = mapped_column(
        Enum(
            AccountSecurityLogsReason,
            name="accountsecuritylogsreason",
            native_enum=True,
            validate_strings=False),
        nullable=False)
    action: Mapped[AccountSecurityLogsAction] = mapped_column(
        Enum(
            AccountSecurityLogsAction,
            name="accountsecuritylogsaction",
            native_enum=True,
            validate_strings=False),
        nullable=False)
    type: Mapped[AccountSecurityLogsType] = mapped_column(
        Enum(
            AccountSecurityLogsType,
            name="accountsecuritylogstype",
            native_enum=True,
            validate_strings=False),
        nullable=False)
    user: Mapped["User"] = relationship("User", back_populates="account_security_logs")
