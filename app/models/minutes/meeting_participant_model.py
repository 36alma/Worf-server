import datetime
from enum import Enum
import uuid

import uuid6
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class MeetingParticipantRole(Enum):
    ATTENDEE = "ATTENDEE"
    CHAIR = "CHAIR"
    LEADER = "LEADER"
    MINUTE_TAKER = "MINUTE_TAKER"
    WITNESS = "WITNESS"


class MeetingParticipantApprovalStatus(Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class MeetingParticipantPresence(Enum):
    """Milyen mértékben volt jelen az ülésen."""
    FULL = "FULL"
    PARTIAL = "PARTIAL"
    ABSENT = "ABSENT"


class MeetingParticipantAttendanceMode(Enum):
    """Hogyan vett részt az ülésen."""
    IN_PERSON = "IN_PERSON"
    ONLINE = "ONLINE"


class MeetingParticipant(Base):
    __tablename__ = "meeting_participant"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    minutes_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_minutes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # NULL = nem regisztrált (külsős) résztvevő, ilyenkor a display_name kötelező.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    role: Mapped[MeetingParticipantRole] = mapped_column(
        SqlEnum(MeetingParticipantRole, name="meeting_participant_role"),
        nullable=False,
        index=True,
    )
    # Csak WITNESS szerepnél releváns.
    approval_status: Mapped[MeetingParticipantApprovalStatus | None] = mapped_column(
        SqlEnum(MeetingParticipantApprovalStatus, name="meeting_participant_approval_status"),
        nullable=True,
        default=None,
    )
    approved_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), nullable=True, default=None)

    # Jelenlét: NULL = nincs rögzítve.
    presence: Mapped[MeetingParticipantPresence | None] = mapped_column(
        SqlEnum(MeetingParticipantPresence, name="meeting_participant_presence"),
        nullable=True,
        default=None,
    )
    attendance_mode: Mapped[MeetingParticipantAttendanceMode | None] = mapped_column(
        SqlEnum(MeetingParticipantAttendanceMode, name="meeting_participant_attendance_mode"),
        nullable=True,
        default=None,
    )
    presence_note: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    # A csoportbeli szerepkör neve a felvétel pillanatában (snapshot) - a jegyzőkönyv
    # jogi rekord, ezért egy későbbi szerepkör-váltás nem írhatja át utólag.
    group_role_name: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, default=func.now())

    __table_args__ = (
        CheckConstraint(
            "user_id IS NOT NULL OR display_name IS NOT NULL",
            name="chk_participant_identity",
        ),
        Index(
            "ux_meeting_participant_minutes_user",
            "minutes_id",
            "user_id",
            unique=True,
            postgresql_where=(user_id.is_not(None)),
        ),
    )
