from typing import TYPE_CHECKING, List
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, Text, DateTime, func, ForeignKey
import uuid6
import uuid
import datetime

if TYPE_CHECKING:
    from models.user.user_model import User
    from models.post.post_model import Post


class PostCategory(Base):
    __tablename__ = "post_category"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    created_by_user: Mapped["User"] = relationship("User", back_populates="post_category")
    posts: Mapped[List["Post"]] = relationship(
        "Post",
        back_populates="category",
        passive_deletes=True,
    )
