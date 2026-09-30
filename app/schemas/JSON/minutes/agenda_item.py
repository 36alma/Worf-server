from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AgendaItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    minutes_id: UUID
    sort_order: int
    title: str
    content_html: Optional[str] = None
    presenter_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
