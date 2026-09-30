from typing import Optional
from pydantic import BaseModel,ConfigDict
from datetime import datetime
from uuid import UUID

from models import SprintStatus


class SprintSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)
    id:UUID
    group_id:UUID
    sprint_name:str
    sprint_goal:Optional[str] = None
    start_date: datetime
    end_date: datetime
    status: SprintStatus
    closed_at: Optional[datetime] = None
    created_at: datetime
    modified_at: Optional[datetime] = None
