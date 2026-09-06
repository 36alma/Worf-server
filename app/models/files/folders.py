from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, String, DateTime, func, ForeignKey, CheckConstraint, Index
import uuid6
import uuid
import datetime
from typing import List, TYPE_CHECKING
if TYPE_CHECKING:
    from models.user.user_model import User
    from models.group.groups_model import Groups
    from models.files.files import Files


class Folders(Base):
    __tablename__ = "folders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scope: Mapped[str] = mapped_column(String, nullable=False)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("groups.id", ondelete="CASCADE"))

    # RESTRICT: a végleges törlés előbb az S3-objektumokat törli, csak utána a sorokat -
    # egy DB-szintű CASCADE megkerülné ezt és árva storage-objektumokat hagyna hátra.
    # Minden törlés az alkalmazás-szintű rekurzív rutinon (FolderService) megy keresztül.
    parent_folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("folders.id", ondelete="RESTRICT"))

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime)

    __table_args__ = (
        CheckConstraint("scope IN ('private', 'group')", name="chk_folder_scope"),
        CheckConstraint(
            "scope != 'group' OR group_id IS NOT NULL",
            name="chk_folder_group_scope"
        ),
        Index("idx_folders_owner", "owner_id"),
        Index("idx_folders_scope", "scope"),
        Index(
            "idx_folders_group",
            "group_id",
            postgresql_where=(group_id.is_not(None))
        ),
        Index("idx_folders_parent", "parent_folder_id"),
        Index(
            "idx_folders_deleted",
            "deleted_at",
            postgresql_where=(deleted_at.is_(None))
        ),
    )

    owner: Mapped["User"] = relationship("User", back_populates="folders")
    group: Mapped["Groups"] = relationship("Groups", back_populates="folders")
    parent: Mapped["Folders"] = relationship(
        "Folders", remote_side=[id], back_populates="subfolders")
    subfolders: Mapped[List["Folders"]] = relationship(
        "Folders", back_populates="parent")
    files: Mapped[List["Files"]] = relationship("Files", back_populates="folder")
