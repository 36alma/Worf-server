import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, String, DateTime, ForeignKey, func, Index, CheckConstraint
from db.base import Base
from uuid6 import uuid7
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.files.files_audit_metadata import FileAuditMetadata


class FileAuditLog(Base):
    __tablename__ = "files_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, nullable=False, default=uuid7)
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("files.id", ondelete="CASCADE"), nullable=True
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("folders.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    timestamp: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "action IN ("
            "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
            "'move', 'copy', "
            "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
            "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
            "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
            "'folder_share_group', 'folder_revoke_share_group', 'folder_copy', "
            "'share_link_create', 'share_link_revoke', 'share_link_access'"
            ")",
            name="chk_audit_action",
        ),
        # A végleges mappatörlés naplósora nem hivatkozhat a mappára (a CASCADE vele törölné),
        # ezért annál az azonosító csak metaadatban szerepel.
        CheckConstraint(
            "file_id IS NOT NULL OR folder_id IS NOT NULL OR action = 'folder_permanent_delete'",
            name="chk_audit_log_target",
        ),
        Index("idx_files_audit_logs_file_id", "file_id"),
        Index("idx_files_audit_logs_folder_id", "folder_id"),
        Index("idx_files_audit_logs_user_id", "user_id"),
        Index("idx_files_audit_logs_timestamp", "timestamp"),
        Index("idx_files_audit_logs_action", "action"),
    )

    metadata_entries: Mapped[list["FileAuditMetadata"]] = relationship(
        "FileAuditMetadata", back_populates="audit_log", cascade="all, delete-orphan"
    )
