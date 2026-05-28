import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, String, TEXT, DateTime, ForeignKey, func, Index, UniqueConstraint
from db.base import Base
from uuid6 import uuid7
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.files.files_audit_logs import FileAuditLog


class FileAuditMetadata(Base):
    __tablename__ = "files_audit_metadata"

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, nullable=False, default=uuid7)
    audit_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("files_audit_logs.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str | None] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("audit_log_id", "key", name="uq_audit_log_metadata_key"),
        Index("idx_files_audit_metadata_key", "key"),
        Index("idx_files_audit_metadata_audit_log_id", "audit_log_id"),
    )

    audit_log: Mapped["FileAuditLog"] = relationship(
        "FileAuditLog", back_populates="metadata_entries"
    )
