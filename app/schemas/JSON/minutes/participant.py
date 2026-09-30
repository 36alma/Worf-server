from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models import MeetingParticipantApprovalStatus, MeetingParticipantRole


class ParticipantSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)
    id: UUID
    minutes_id: UUID
    user_id: Optional[UUID] = None
    display_name: Optional[str] = None
    role: MeetingParticipantRole
    approval_status: Optional[MeetingParticipantApprovalStatus] = None
    approved_at: Optional[datetime] = None
    # Csak WITNESS-nél kitöltve (`get` számolja): alkalmas-e még a hitelesítő, és ha nem, miért
    # (MinutesErrorCode érték). Más szerepnél null.
    is_eligible: Optional[bool] = None
    eligibility_issue: Optional[str] = None
    created_at: datetime
