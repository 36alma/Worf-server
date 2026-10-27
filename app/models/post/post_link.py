import datetime
import uuid
from sqlalchemy import CheckConstraint, UUID, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
import uuid6
from db.base import Base


class PostLink(Base):
    """Csoportos bejegyzés kapcsolata egy ugyanazon csoporthoz tartozó feladattal, sprinttel, jegyzőkönyvvel
    vagy fájllal. Az `entity_id` polimorf (nincs FK): a megszűnt entitás kapcsolata olvasáskor kimarad."""
    __tablename__ = "post_link"
    __table_args__ = (
        UniqueConstraint("post_id", "entity_type", "entity_id", name="uq_post_link"),
        CheckConstraint("entity_type IN ('task', 'sprint', 'minutes', 'file')", name="ck_post_link_entity_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("post.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
