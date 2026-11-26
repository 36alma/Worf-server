from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from schemas.IN.bearer import Bearer
from schemas.JSON.poll import PollStatus


class PollBase(Bearer):
    group_id: str
    poll_id: str


class CreatePoll(Bearer):
    group_id: str
    question: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(default_factory=list, max_length=50)
    allow_multiple: bool = False
    max_choices: Optional[int] = Field(default=None, ge=2)
    is_anonymous: bool = False
    show_results_before_close: bool = False


class ModifyPoll(PollBase):
    question: Optional[str] = Field(default=None, min_length=1, max_length=500)
    allow_multiple: Optional[bool] = None
    max_choices: Optional[int] = Field(default=None, ge=2)
    clear_max_choices: bool = False
    is_anonymous: Optional[bool] = None
    show_results_before_close: Optional[bool] = None


class GetPoll(PollBase):
    pass


class ListPolls(Bearer):
    group_id: str
    status: Optional[PollStatus] = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class ActivatePoll(PollBase):
    pass


class ClosePoll(PollBase):
    pass


class DeletePoll(PollBase):
    pass


class AddPollOption(PollBase):
    text: str = Field(min_length=1, max_length=255)


class ModifyPollOption(PollBase):
    option_id: str
    text: str = Field(min_length=1, max_length=255)


class ReorderPollOptions(PollBase):
    option_ids: list[str] = Field(min_length=1, max_length=50)


class DeletePollOption(PollBase):
    option_id: str


class CastVote(BaseModel):
    """Szavazat leadása. Bearer mellett `group_id` + `poll_id` kell (a token ilyenkor nem kell és figyelmen
    kívül marad); Bearer nélkül a szavazó `token` azonosít, és az adja a szavazást is."""
    model_config = ConfigDict(extra="forbid")

    Bearer: Optional[str] = Field(default=None, alias="Bearer")
    content_type: str = Field(default="application/json", alias="content-type")
    group_id: Optional[str] = None
    poll_id: Optional[str] = None
    token: Optional[str] = Field(default=None, min_length=3, max_length=256)
    option_ids: list[str] = Field(min_length=1, max_length=50)


class CastVoteBearer(PollBase):
    """A `CastVote` Bearer-es ága: a `RequiredGroupPermissions` csak `Bearer` sémából tudja kiolvasni a tokent."""
    option_ids: list[str] = Field(min_length=1, max_length=50)


class IssueVoteToken(PollBase):
    user_id: str
    ttl_hours: int = Field(default=72, ge=1, le=720)


class RevokeVoteToken(PollBase):
    user_id: str
