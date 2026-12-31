from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import BIGINT, INTEGER, TEXT, UUID, String, DateTime, func, ForeignKey, CheckConstraint, Index
import uuid6
import uuid
import datetime
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.user.user_model import User
    from models.group.groups_model import Groups
    from models.files.folders import Folders


class Files(Base):
    __tablename__ = "files"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(TEXT,default="application/octet-stream",nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(BIGINT)

    bucket: Mapped[str] = mapped_column(TEXT, nullable=False, default='worf_files')

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scope: Mapped[str] = mapped_column(TEXT, nullable=False)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("groups.id", ondelete="CASCADE"))

    # RESTRICT: lásd Folders.parent_folder_id kommentjét - a végleges törlés
    # alkalmazás-szinten (FolderService) törli előbb az S3-objektumokat.
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("folders.id", ondelete="RESTRICT"))

    uploaded_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime)

    # kép-thumbnail/preview feldolgozás állapota - a háttérfeladat (upload_service)
    # állítja 'pending' -> 'ready'/'failed'-re; nem-kép fájloknál 'none' marad.
    thumbnail_status: Mapped[str] = mapped_column(
        TEXT, nullable=False, default='none', server_default='none')
    # eddigi generálási próbálkozások és a legutóbbi ideje (újrapróbáláshoz)
    thumbnail_attempts: Mapped[int] = mapped_column(
        INTEGER, nullable=False, default=0, server_default='0')
    thumbnail_attempted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime)
    thumbnail_path: Mapped[str | None] = mapped_column(TEXT)
    preview_path: Mapped[str | None] = mapped_column(TEXT)
    width: Mapped[int | None] = mapped_column(INTEGER)
    height: Mapped[int | None] = mapped_column(INTEGER)

    __table_args__ = (
        CheckConstraint("scope IN ('private', 'group')", name="check_scope"),
        CheckConstraint(
            "scope != 'group' OR group_id IS NOT NULL",
            name="chk_group_scope"
        ),
        CheckConstraint(
            "thumbnail_status IN ('none', 'pending', 'ready', 'failed')",
            name="chk_thumbnail_status"
        ),
        Index("idx_files_owner", "owner_id"),
        Index("idx_files_scope", "scope"),
        Index(
            "idx_files_group",
            "group_id",
            postgresql_where=(group_id.is_not(None))
        ),
        Index(
            "idx_files_folder",
            "folder_id",
            postgresql_where=(folder_id.is_not(None))
        ),
        Index(
            "idx_files_deleted",
            "deleted_at",
            postgresql_where=(deleted_at.is_(None))
        ),

    )

    user: Mapped["User"] = relationship("User", back_populates="files")
    group: Mapped["Groups"] = relationship("Groups", back_populates="files")
    folder: Mapped["Folders"] = relationship("Folders", back_populates="files")
