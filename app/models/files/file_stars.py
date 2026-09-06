import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, DateTime, ForeignKey, func, CheckConstraint, Index
from db.base import Base
from uuid6 import uuid7


class FileStarModel(Base):
    """Per-user csillagozás fájlokra és mappákra.

    Egy sor vagy egy fájlt, vagy egy mappát jelöl (sosem mindkettőt/egyiket
    sem) - ugyanaz a dupla-cél minta, mint a `files_audit_logs`-nál. Külön
    kapcsolótábla, nem a `Files`/`Folders` mezője, mert a csillagozás
    per-user állapot, nem a fájl/mappa tulajdonsága.
    """

    __tablename__ = "file_stars"

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, nullable=False, default=uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("files.id", ondelete="CASCADE"), nullable=True)
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID, ForeignKey("folders.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "(file_id IS NOT NULL AND folder_id IS NULL) OR "
            "(file_id IS NULL AND folder_id IS NOT NULL)",
            name="chk_file_star_target",
        ),
        Index(
            "uq_file_star_user_file", "user_id", "file_id",
            unique=True, postgresql_where=(file_id.is_not(None)),
        ),
        Index(
            "uq_file_star_user_folder", "user_id", "folder_id",
            unique=True, postgresql_where=(folder_id.is_not(None)),
        ),
        Index("idx_file_stars_user", "user_id"),
    )
