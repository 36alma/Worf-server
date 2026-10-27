import datetime
import uuid
from sqlalchemy import CheckConstraint, UUID, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base


class PostReview(Base):
    """Jóváhagyási kérelem egy bejegyzéshez. Egy bejegyzésnek egyszerre legfeljebb egy `pending` kérelme lehet."""
    __tablename__ = "post_review"
    __table_args__ = (
        CheckConstraint("decision IN ('pending', 'approved', 'rejected', 'withdrawn')", name="ck_post_review_decision"),
        Index(
            "uq_post_review_one_pending", "post_id", unique=True,
            postgresql_where=text("decision = 'pending'"), sqlite_where=text("decision = 'pending'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decision: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    decided_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True)
