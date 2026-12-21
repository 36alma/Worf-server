from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models import (
    MeetingParticipantApprovalStatus,
    MeetingParticipantAttendanceMode,
    MeetingParticipantPresence,
    MeetingParticipantRole,
)


class ParticipantSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)
    id: UUID
    minutes_id: UUID
    user_id: Optional[UUID] = None
    display_name: Optional[str] = None
    role: MeetingParticipantRole
    approval_status: Optional[MeetingParticipantApprovalStatus] = None
    approved_at: Optional[datetime] = None
    # Jelenlét: mérték (FULL/PARTIAL/ABSENT), mód (IN_PERSON/ONLINE), rövid megjegyzés.
    presence: Optional[MeetingParticipantPresence] = None
    attendance_mode: Optional[MeetingParticipantAttendanceMode] = None
    presence_note: Optional[str] = None
    # Csoportbeli szerepkör neve a felvétel pillanatában (snapshot).
    group_role_name: Optional[str] = None
    # Csak WITNESS-nél kitöltve (`get` számolja): alkalmas-e még a hitelesítő, és ha nem, miért
    # (MinutesErrorCode érték). Más szerepnél null.
    is_eligible: Optional[bool] = None
    eligibility_issue: Optional[str] = None
    created_at: datetime
