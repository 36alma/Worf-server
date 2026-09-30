from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from models import MeetingMinutesStatus, MeetingParticipantApprovalStatus
from schemas.JSON.minutes.agenda_item import AgendaItemSchema
from schemas.JSON.minutes.attachment import AttachmentSchema
from schemas.JSON.minutes.participant import ParticipantSchema


class MinutesViewerSchema(BaseModel):
    """A jegyzőkönyvet lekérő felhasználó saját helyzete - a frontendnek nem kell a
    titkosított user_id-kat összehasonlítania a gombok megjelenítéséhez."""
    model_config = ConfigDict(use_enum_values=True)
    is_witness: bool
    can_vote: bool
    my_approval_status: Optional[MeetingParticipantApprovalStatus] = None


class MeetingMinutesDetailSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)
    id: UUID
    root_minutes_id: Optional[UUID] = None
    group_id: UUID
    calendar_event_id: Optional[UUID] = None
    subject: str
    meeting_date: datetime
    location: Optional[str] = None
    minute_taker_id: Optional[UUID] = None
    minute_taker_fullname: Optional[str] = None
    # `get` számolja: a jegyzőkönyvvezető még alkalmas-e (null: nincs jegyzőkönyvvezető)
    minute_taker_is_eligible: Optional[bool] = None
    status: MeetingMinutesStatus
    version: int
    rejection_reason: Optional[str] = None
    # Felhasználói archiválás jelzője (nem az ARCHIVED státusz) és címkék - lásd MeetingMinutesSchema.
    archived_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    tags: list[str] = []
    created_at: datetime
    updated_at: datetime
    agenda_items: list[AgendaItemSchema] = []
    participants: list[ParticipantSchema] = []
    attachments: list[AttachmentSchema] = []
    viewer: Optional[MinutesViewerSchema] = None
