from typing import Optional

from pydantic import Field

from schemas.IN.bearer import Bearer


class DashboardSummary(Bearer):
    pass


class DashboardActivity(Bearer):
    """Csoportokon átívelő tevékenységfolyam, kurzor-lapozással (`before` az előző válasz `next_before`-ja)."""
    before: Optional[str] = Field(default=None, max_length=200)
    load_number: int = Field(default=20, ge=1, le=50)
    group_id: Optional[str] = None
    types: Optional[list[str]] = Field(default=None, max_length=20)
