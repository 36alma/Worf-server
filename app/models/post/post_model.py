from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
from sqlalchemy import Index, UUID, Text, DateTime, func, ForeignKey, Boolean, String
import uuid6
import uuid
import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.user.user_model import User
    from models.post.post_category import PostCategory
    from models.group.groups_model import Groups


class Post(Base):
    __tablename__ = "post"
    __table_args__ = (Index("ix_post_is_pinned_pinned_at", "is_pinned", "pinned_at"),
        Index("ix_post_status_publish_at", "status", "publish_at"),
        Index("ix_post_status_expires_at", "status", "expires_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_global: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="published", server_default="published", index=True)
    comments_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true")
    expires_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)
    publish_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)
    is_pinned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false")
    pinned_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, index=True)
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("groups.id", ondelete="SET NULL"), nullable=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post_category.id", ondelete="SET NULL"), nullable=True)
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    group: Mapped["Groups"] = relationship("Groups", back_populates="posts")
    category: Mapped["PostCategory"] = relationship("PostCategory", back_populates="posts")
    author: Mapped["User"] = relationship(
        "User", back_populates="posts", foreign_keys=[author_id])
