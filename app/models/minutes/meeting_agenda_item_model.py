import datetime
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UUID, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingAgendaItem(Base):
    __tablename__ = "meeting_agenda_item"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    minutes_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_minutes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    # Szabad, szanitizált rich text HTML (Word-dokumentum-szerű szerkesztés,
    # @mention/`/`parancs chipekkel) - nincs külön discussion/decision mező.
    content_html: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    presenter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    __table_args__ = (
        Index("ix_meeting_agenda_item_minutes_sort", "minutes_id", "sort_order"),
    )
