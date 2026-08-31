import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import (
    UUID, BIGINT, String, TEXT, DateTime, ForeignKey, func, Index, CheckConstraint,
)
from db.base import Base
from uuid6 import uuid7


class FileShareLink(Base):
    """Nyilvános, hitelesítés nélkül elérhető megosztási link egy fájlhoz.

    A token két részből áll: `lookup_id` (plaintext, indexelt, csak
    keresésre jó) + a hozzá tartozó titok Argon2-hashe `token_hash`-ben -
    ugyanaz a "JTI + hashelt token" minta, mint az access tokeneknél
    (`services/auth/token/`), mert a hashelt titkot nem lehet közvetlenül
    WHERE-ben keresni. Lásd `services/files/share_link_service.py`.
    """
    __tablename__ = "file_share_links"

    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, nullable=False, default=uuid7)
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    lookup_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    token_hash: Mapped[str] = mapped_column(TEXT, nullable=False)
    permission: Mapped[str] = mapped_column(TEXT, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(TEXT, nullable=True)

    expires_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now())
    last_accessed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime, nullable=True)
    access_count: Mapped[int] = mapped_column(BIGINT, nullable=False, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint("permission IN ('view', 'download')", name="chk_share_link_permission"),
        Index("idx_file_share_links_file_id", "file_id"),
        Index(
            "idx_file_share_links_active",
            "revoked_at",
            postgresql_where=(revoked_at.is_(None)),
        ),
    )
