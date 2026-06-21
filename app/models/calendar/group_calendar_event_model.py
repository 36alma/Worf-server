import datetime
from typing import Optional
import uuid
import uuid6
from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID
from db.base import Base


class GroupCalendarEvent(Base):
    __tablename__ = "group_calendar_event"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7,)
    calendar_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "group_calendar.id", ondelete="CASCADE"), nullable=False, index=True,)

    # 1 táblás trükk: SINGLE / SERIES / EXCEPTION
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="SINGLE", index=True)

    # EXCEPTION esetén melyik sorozathoz tartozik
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey(
        "group_calendar_event.id", ondelete="CASCADE"), nullable=True, index=True,)

    name: Mapped[str] = mapped_column(String, nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String, nullable=True, default=None)

    all_day: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # SINGLE: start/end itt
    # SERIES: a sorozat "alap" start/end (dtstart)
    # EXCEPTION: override start/end (ha módosítás)
    start_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime, nullable=True, default=None)
    end_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime, nullable=True, default=None)

    # Sorozat szabály (SERIES-nél)
    rrule: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default=None)
    until_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime, nullable=True, default=None)
    count_n: Mapped[Optional[int]] = mapped_column(nullable=True, default=None)

    # Kivétel illesztése (EXCEPTION-nél): melyik eredeti előfordulást érinti
    original_start_at: Mapped[Optional[datetime.datetime]
                              ] = mapped_column(DateTime, nullable=True, default=None)
    is_cancelled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_global: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/Budapest")

    __table_args__ = (
        CheckConstraint("kind IN ('SINGLE','SERIES','EXCEPTION')", name="ck_event_kind"),
        # minimál sanity:
        CheckConstraint(
            "(kind != 'SERIES') OR (rrule IS NOT NULL)",
            name="ck_series_requires_rrule",
        ),
        CheckConstraint(
            "(kind != 'EXCEPTION') OR (parent_id IS NOT NULL AND original_start_at IS NOT NULL)",
            name="ck_exception_requires_parent_and_original",
        ),
    )
