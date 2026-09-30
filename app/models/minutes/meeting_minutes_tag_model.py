import datetime
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Index, String, UUID, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingMinutesTag(Base):
    __tablename__ = "meeting_minutes_tag"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    minutes_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_minutes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # A csoport szerinti címkelistához / szűréshez (a jegyzőkönyv group_id-jának másolata).
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("groups.id", ondelete="CASCADE"),
        nullable=False,
    )
    # `name`: a beírt (megjelenített) alak; `name_key`: casefold-olt kulcs az egyediséghez és szűréshez.
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    name_key: Mapped[str] = mapped_column(String(50), nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    __table_args__ = (
        Index("ux_meeting_minutes_tag_minutes_key", "minutes_id", "name_key", unique=True),
        Index("ix_meeting_minutes_tag_group_key", "group_id", "name_key"),
    )
