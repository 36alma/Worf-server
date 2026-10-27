import datetime
import uuid
from sqlalchemy import UUID, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base


class PostRevision(Base):
    """A bejegyzés korábbi címe/tartalma. Minden címet vagy tartalmat érintő módosítás a csere ELŐTT elmenti
    az addigi állapotot; `changed_by` az, aki ezt a verziót lecserélte."""
    __tablename__ = "post_revision"
    __table_args__ = (UniqueConstraint("post_id", "version", name="uq_post_revision_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
