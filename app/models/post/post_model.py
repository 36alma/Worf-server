from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
from sqlalchemy import UUID, Text, DateTime, func, ForeignKey, Boolean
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

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_global: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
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
    author: Mapped["User"] = relationship("User", back_populates="posts")
