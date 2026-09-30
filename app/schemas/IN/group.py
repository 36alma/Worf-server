import datetime
from typing import Optional
from pydantic import Field
from schemas.IN.bearer import Bearer


class CreateGroup(Bearer):
    name: str
    description: Optional[str] = None


class GroupBaseModel(Bearer):
    group_id: str


class DeleteGroup(GroupBaseModel):
    pass


class GetUserGroup(Bearer):
    pass


class GetGroups(Bearer):
    pass


class GetGroup(GroupBaseModel):
    pass


class GetGroupUsers(GroupBaseModel):
    pass


class GetGroupMissingUsersAdmin(GroupBaseModel):
    page_number: int = Field(default=1, ge=1)
    load_user_number: int = Field(default=20, ge=1, le=200)


class ModifyGroupBase(GroupBaseModel):
    group_name: Optional[str] = None
    group_description: Optional[str] = None


class CreateAddUserToGroup(GroupBaseModel):
    user_id: str


class DeleteRemoveUserFromGroup(GroupBaseModel):
    user_id: str


class AddGroupMemberRole(GroupBaseModel):
    user_id: str
    group_role_id: str


class ModifyGroupMemberRole(GroupBaseModel):
    user_id: str
    group_role_id: str


class RemoveGroupMemberRole(GroupBaseModel):
    user_id: str


class CreateGroupRole(GroupBaseModel):
    group_role_name: str
    group_role_description: Optional[str] = None


class GetGroupRole(GroupBaseModel):
    pass


class ModifyGroupRole(GroupBaseModel):
    group_role_id: str
    group_role_name: Optional[str] = None
    group_role_description: Optional[str] = None


class DeleteGroupRole(GroupBaseModel):
    group_role_id: str


class GetAllGroupPermission(GroupBaseModel):
    pass


class GetAllGroupPermissionAdmin(Bearer):
    pass


class GetUserGroupPermission(Bearer):
    group_id: str


class SetGroupRoleFixedPermission(GroupBaseModel):
    group_role_id: str
    group_permission_ids: list[str] = Field(default_factory=list)


class CreateGroupCalendar(GroupBaseModel):
    group_role_id: Optional[str] = None
    calendar_name: str
    calendar_description: Optional[str] = None


class GetGroupCalendar(GroupBaseModel):
    group_role_id: Optional[str] = None


class ModifyGroupCalendar(GroupBaseModel):
    group_role_id: Optional[str] = None
    group_calendar_id: str
    calendar_name: Optional[str] = None
    calendar_description: Optional[str] = None


class DeleteGroupCalendar(GroupBaseModel):
    group_role_id: Optional[str] = None
    group_calendar_id: str


class CreateGroupCalendarEvent(GroupBaseModel):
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


class GetGroupCalendarEvent(GroupBaseModel):
    group_role_id: Optional[str] = None
    group_calendar_id: str
    include_cancelled: bool = False
    only_global: bool = False


class ModifyGroupCalendarEvent(GroupBaseModel):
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


class DeleteGroupCalendarEvent(GroupBaseModel):
    group_role_id: Optional[str] = None
    group_calendar_id: str
    group_calendar_event_id: str


class DeleteGlobalGroupCalendarEvent(Bearer):
    group_calendar_event_id: str


class SetEventRsvp(GroupBaseModel):
    group_calendar_event_id: str
    status: str


class GetEventRsvp(GroupBaseModel):
    group_calendar_event_id: str


class MarkEventAttendance(GroupBaseModel):
    group_calendar_event_id: str
    user_id: str
    attended: bool
    note: Optional[str] = None


class GetEventAttendance(GroupBaseModel):
    group_calendar_event_id: str


class CreateEventInvitation(GroupBaseModel):
    group_calendar_event_id: str
    invited_user_id: str


class RespondEventInvitation(GroupBaseModel):
    group_calendar_event_id: str
    status: str


class GetEventInvitation(GroupBaseModel):
    group_calendar_event_id: str


class GetEventParticipants(GroupBaseModel):
    group_calendar_event_id: str


class GetUpcomingCalendarEventsAll(Bearer):
    """Csoportokon átívelő közelgő események (az ismétlődések kibontva). `from`/`to` alapértéke:
    most és +14 nap; időzóna nélküli érték UTC-nek számít."""
    from_at: Optional[datetime.datetime] = Field(default=None, alias="from")
    to_at: Optional[datetime.datetime] = Field(default=None, alias="to")
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=100)
