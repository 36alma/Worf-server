import datetime
from typing import Literal, Optional

from pydantic import Field

from schemas.IN.bearer import Bearer


class CreateTask(Bearer):
    issue_key: str
    summary: str
    description: Optional[str] = None
    task_type: str = "TASK"
    status: str = "TODO"
    priority: str = "MEDIUM"
    reporter_id: Optional[str] = None
    assignee_id: Optional[str] = None
    group_id: str
    parent_task_id: Optional[str] = None
    story_points: Optional[int] = None
    sprint_id: Optional[str] = None


class DeleteTask(Bearer):
    group_id: str
    task_id: list[str]


class GetTask(Bearer):
    group_id: str
    task_id: str


class GetTaskPanel(Bearer):
    group_id: str
    page_number: int = Field(ge=1)
    load_task_number: int = Field(ge=1, le=100)
    scope: Literal["all", "assigned_to_me", "reported_by_me"] = "all"
    sprint_id: Optional[str] = None
    backlog_only: bool = False
    include_archived: bool = False


class GetTaskPanelAll(Bearer):
    """Csoportokon átívelő panel: csak azokból a csoportokból jön task, ahol a hívónak
    `group.task.read` joga van (a többi csendben kimarad). A `sprint_id`/`backlog_only`
    csoport-specifikus, ezért itt nincs."""
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=50)
    scope: Literal["all", "assigned_to_me", "reported_by_me"] = "assigned_to_me"
    exclude_done: bool = False
    overdue_only: bool = False
    include_archived: bool = False


class ModifyTask(Bearer):
    group_id: str
    task_id: str
    summary: Optional[str] = None
    description: Optional[str] = None
    task_type: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    assignee_id: Optional[str] = None
    reporter_id: Optional[str] = None
    story_points: Optional[int] = None
    due_at: Optional[datetime.datetime] = None
    started_at: Optional[datetime.datetime] = None
    completed_at: Optional[datetime.datetime] = None
    is_archived: Optional[bool] = None
    sprint_id: Optional[str] = None
    unassign_sprint: bool = False
    parent_task_id: Optional[str] = None
    unassign_parent: bool = False


class CreateTaskCategory(Bearer):
    group_id: str
    name: str
    description: Optional[str] = None
    color: str = "#2563EB"
    is_global: bool = False
    created_by: Optional[str] = None


class GetTaskCategory(Bearer):
    group_id: str
    task_category_id: Optional[str] = None
    is_global: Optional[bool] = None
    limit: int = Field(default=50, ge=1, le=200)  # SECURITY FIX: VULN-010


class ModifyTaskCategory(Bearer):
    group_id: str
    task_category_id: str
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None
    is_global: Optional[bool] = None
    task_group_id: Optional[str] = None


class DeleteTaskCategory(Bearer):
    group_id: str
    task_category_id: str


class CreateTaskComment(Bearer):
    group_id: str
    task_id: str
    author_id: Optional[str] = None
    comment: str


class ModifyTaskComment(Bearer):
    group_id: str
    task_comment_id: str
    comment: str


class DeleteTaskComment(Bearer):
    group_id: str
    task_comment_id: str


class GetTaskComments(Bearer):
    group_id: str
    task_id: str
    limit: int = Field(default=50, ge=1, le=200)  # SECURITY FIX: VULN-010


class GetTaskHistory(Bearer):
    group_id: str
    task_id: str
    limit: int = Field(default=50, ge=1, le=200)  # SECURITY FIX: VULN-010
