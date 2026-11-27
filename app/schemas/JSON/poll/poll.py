from datetime import datetime
from typing import Optional
from .status import PollStatus
from pydantic import BaseModel
from uuid import UUID
from .option import PollOption
from typing import List
class PollModel(BaseModel):
    id:UUID
    group_id:UUID
    created_by:Optional[str] = None
    question:str
    allow_multiple:bool
    max_choices:Optional[int] = None
    is_anonymous:bool = False
    show_results_before_close:bool = False
    status:PollStatus = PollStatus.DRAFT
    closed_at:Optional[datetime] = None
    created_at:datetime = datetime.now()
    options:List[PollOption] = []
    total_voters:Optional[int] = None
    has_voted:Optional[bool] = None
