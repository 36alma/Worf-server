import datetime
from typing import Optional
from pydantic import Field
from schemas.IN.bearer import Bearer
class CreateGroup(Bearer):
    name:str
    description:Optional[str] = None

class DeleteGroup(Bearer):
    group_id:str

class GetUserGroup(Bearer):
    pass

class GetGroups(Bearer):
    pass

class GetGroup(Bearer):
    group_id: str

class ModifyGroupBase(Bearer):
    group_id:str
    group_name:Optional[str] = None
    group_description:Optional[str] = None


class CreateAddUserToGroup(Bearer):
    group_id:str
    user_id:str

class DeleteRemoveUserFromGroup(Bearer):
    group_id:str
    user_id:str


class CreateGroupRole(Bearer):
    group_id: str
    group_role_name: str
    group_role_description: Optional[str] = None


class GetGroupRole(Bearer):
    group_id: str


class ModifyGroupRole(Bearer):
    group_id: str
    group_role_id: str
    group_role_name: Optional[str] = None
    group_role_description: Optional[str] = None


class DeleteGroupRole(Bearer):
    group_id: str
    group_role_id: str


class GetAllGroupPermission(Bearer):
    pass


class SetGroupRoleFixedPermission(Bearer):
    group_id: str
    group_role_id: str
    group_permission_ids: list[str] = Field(default_factory=list)


class CreateGroupCalendar(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    calendar_name: str
    calendar_description: Optional[str] = None


class GetGroupCalendar(Bearer):
    group_id: str
    group_role_id: Optional[str] = None


class ModifyGroupCalendar(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str
    calendar_name: Optional[str] = None
    calendar_description: Optional[str] = None


class DeleteGroupCalendar(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str


class CreateGroupCalendarEvent(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str
    kind: str
    name: str
    parent_id: Optional[str] = None
    location: Optional[str] = None
    all_day: Optional[bool] = None
    start_at: Optional[datetime.datetime] = None
    end_at: Optional[datetime.datetime] = None
    rrule: Optional[str] = None
    until_at: Optional[datetime.datetime] = None
    count_n: Optional[int] = None
    original_start_at: Optional[datetime.datetime] = None
    is_cancelled: bool = False
    timezone: Optional[str] = None
    is_global: bool = False


class GetGroupCalendarEvent(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str
    include_cancelled: bool = False
    only_global: bool = False


class ModifyGroupCalendarEvent(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str
    group_calendar_event_id: str
    calendar_id: Optional[str] = None
    kind: Optional[str] = None
    name: Optional[str] = None
    parent_id: Optional[str] = None
    location: Optional[str] = None
    all_day: Optional[bool] = None
    start_at: Optional[datetime.datetime] = None
    end_at: Optional[datetime.datetime] = None
    rrule: Optional[str] = None
    until_at: Optional[datetime.datetime] = None
    count_n: Optional[int] = None
    original_start_at: Optional[datetime.datetime] = None
    is_cancelled: Optional[bool] = None
    timezone: Optional[str] = None
    is_global: Optional[bool] = None


class DeleteGroupCalendarEvent(Bearer):
    group_id: str
    group_role_id: Optional[str] = None
    group_calendar_id: str
    group_calendar_event_id: str

class DeleteGlobalGroupCalendarEvent(Bearer):
    group_calendar_event_id: str