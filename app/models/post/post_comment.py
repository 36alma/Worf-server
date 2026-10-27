import datetime
import uuid
from sqlalchemy import UUID, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base


class PostComment(Base):
    """Hozzászólás egy bejegyzéshez. A `content` mezőszinten titkosított (`DataEncryption`).
    Egy szint válasz engedett: a `parent_id` csak felső szintű hozzászólásra mutathat."""
    __tablename__ = "post_comment"
    __table_args__ = (Index("ix_post_comment_post_created", "post_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), nullable=False)
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post_comment.id", ondelete="CASCADE"), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    edited_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)


class PostReaction(Base):
    """Reakció egy bejegyzésre (`comment_id IS NULL`) vagy hozzászólásra. Az `emoji` zárt kulcslistából való."""
    __tablename__ = "post_reaction"
    __table_args__ = (
        UniqueConstraint(
            "post_id", "comment_id", "user_id", "emoji",
            name="uq_post_reaction", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), nullable=False, index=True)
    comment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post_comment.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
