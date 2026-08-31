from datetime import datetime
from typing import Optional

from pydantic import Field

from schemas.IN.bearer import Bearer


class SprintBase(Bearer):
    group_id: str
    sprint_id: str


class SprintCreate(Bearer):
    group_id: str
    sprint_name: str = Field(min_length=1, max_length=255)
    start_date: datetime
    end_date: datetime
    sprint_goal: Optional[str] = None


class SprintModify(SprintBase):
    sprint_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    sprint_goal: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class SprintList(Bearer):
    group_id: str
    limit: int = Field(default=50, ge=1, le=200)
