from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from models import MeetingMinutesStatus


class MeetingMinutesSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)
    id: UUID
    root_minutes_id: Optional[UUID] = None
    group_id: UUID
    calendar_event_id: Optional[UUID] = None
    subject: str
    meeting_date: datetime
    location: Optional[str] = None
    minute_taker_id: Optional[UUID] = None
    status: MeetingMinutesStatus
    version: int
    rejection_reason: Optional[str] = None
    # Felhasználói archiválás jelzője (nem az ARCHIVED státusz) és a kukába tétel ideje.
    archived_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    # A címkéket a list/get/versions/trash útvonalak töltik ki (nincs ORM relationship).
    tags: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
