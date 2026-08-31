import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, Boolean, DateTime, ForeignKey, func, Index, UniqueConstraint
from db.base import Base
from uuid6 import uuid7


class FolderSharesModel(Base):
    __tablename__ = "folders_shares"

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, nullable=False, default=uuid7)
    folder_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("folders.id", ondelete="CASCADE"), nullable=False)
    shared_with_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    shared_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("users.id"), nullable=False)

    can_view: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_download: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    can_upload: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_edit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_delete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    can_share: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    shared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now())
    expiration_date: Mapped[datetime.datetime | None] = mapped_column(
        DateTime, nullable=True, default=None)

    __table_args__ = (
        UniqueConstraint("folder_id", "shared_with_user_id", name="uq_folder_user_share"),
        Index("idx_folder_shares_user", "shared_with_user_id"),
        Index("idx_folder_shares_folder", "folder_id"),
    )
