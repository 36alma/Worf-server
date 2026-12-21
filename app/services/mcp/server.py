from datetime import datetime
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from schemas.IN.minutes import EventParticipantSelection as EventParticipantSelectionIn
from services.mcp.file_tools import (
    delete_file_impl,
    get_file_metadata_impl,
    list_files_impl,
    list_group_shares_impl,
    list_user_shares_impl,
    revoke_group_share_impl,
    revoke_user_share_impl,
    share_file_with_group_impl,
    share_file_with_user_impl,
)
from services.mcp.minutes_tools import (
    add_minutes_tags_impl,
    add_participant_impl,
    analyze_minutes_import_impl,
    archive_minutes_impl,
    cast_witness_vote_impl,
    confirm_participants_from_event_impl,
    create_agenda_item_impl,
    create_minutes_impl,
    delete_agenda_item_impl,
    delete_minutes_impl,
    export_minutes_pdf_impl,
    finalize_minutes_impl,
    get_minutes_impl,
    link_attachment_impl,
    list_calendar_attendance_candidates_impl,
    list_minutes_impl,
    list_minutes_tags_impl,
    list_minutes_trash_impl,
    list_all_pending_witness_minutes_impl,
    list_minute_taker_candidates_impl,
    list_minutes_versions_impl,
    list_pending_witness_minutes_impl,
    list_witness_candidates_impl,
    recall_minutes_impl,
    modify_agenda_item_impl,
    modify_minutes_impl,
    modify_participant_impl,
    remove_minutes_tags_impl,
    remove_participant_impl,
    restore_deleted_minutes_impl,
    restore_minutes_version_impl,
    revise_minutes_impl,
    unarchive_minutes_impl,
    unlink_attachment_impl,
)
from services.mcp.group_tools import (
    add_group_member_impl,
    assign_group_member_role_impl,
    create_group_impl,
    modify_group_member_role_impl,
    remove_group_member_impl,
    remove_group_member_role_impl,
)
from services.mcp.read_tools import (
    get_group_impl,
    list_global_posts_impl,
    list_group_posts_impl,
    list_my_groups_impl,
)
from services.mcp.sprint_tools import (
    close_sprint_impl,
    create_sprint_impl,
    delete_sprint_impl,
    get_sprint_impl,
    list_sprints_impl,
    modify_sprint_impl,
    start_sprint_impl,
)
from services.mcp.task_tools import (
    create_task_impl,
    delete_task_impl,
    get_task_impl,
    list_tasks_impl,
    modify_task_impl,
)

mcp_server = FastMCP(
    name="Worf API",
    instructions=(
        "Worf API MCP server. Provides access to group management (create groups, "
        "manage members and member roles), task and sprint management, group and "
        "global posts (read-only), file management (list/metadata/delete/share), and "
        "meeting minutes (jegyzőkönyv) management: header/agenda item/participant/"
        "attachment CRUD, the finalize/witness-approval state machine, AI-assisted "
        "import analysis of uploaded Word/PDF documents, and a two-step calendar "
        "attendance import (list candidates from a linked event's invitees/"
        "attendees, then confirm only the selected ones as participants). A "
        "meeting minutes agenda item's content is a single free rich-text HTML "
        "field (Word-document-like editing, no separate structured action items) - "
        "create a real task from within it with `create_task`, not a dedicated tool."
    ),
)


@mcp_server.tool()
def health_check() -> str:
    """Check if the MCP server is running."""
    return "ok"


@mcp_server.tool()
def list_my_groups() -> list[dict[str, str | int | None]]:
    """List the groups the authenticated user is a member of."""
    return list_my_groups_impl()


@mcp_server.tool()
def get_group(group_id: str) -> dict[str, str | int | None]:
    """Get a single group's details. `group_id` is the opaque encrypted group
    id returned by `list_my_groups`. The caller must be a member of the group."""
    return get_group_impl(group_id)


@mcp_server.tool()
def create_group(name: str, description: str | None = None) -> dict[str, Any] | None:
    """Create a new group. Requires the caller's role to carry the
    'group.create' permission."""
    return create_group_impl(name, description)


@mcp_server.tool()
def add_group_member(group_id: str, user_id: str) -> dict[str, Any] | None:
    """Add a user to a group. `group_id`/`user_id` are opaque encrypted ids.
    Requires the caller's role to carry the 'group.create.add.usertogroup'
    permission."""
    return add_group_member_impl(group_id, user_id)


@mcp_server.tool()
def remove_group_member(group_id: str, user_id: str) -> dict[str, Any] | None:
    """Remove a user from a group. `group_id`/`user_id` are opaque encrypted
    ids. Requires the caller's role to carry the
    'group.delete.remove.userfromgroup' permission."""
    return remove_group_member_impl(group_id, user_id)


@mcp_server.tool()
def assign_group_member_role(group_id: str, user_id: str, group_role_id: str) -> dict[str, Any]:
    """Assign a group role to a member that has no role yet. `group_id`/`user_id`
    are opaque encrypted ids, `group_role_id` is a plain UUID. Requires the
    caller's group role to carry the 'group.role.modify' permission."""
    return assign_group_member_role_impl(group_id, user_id, group_role_id)


@mcp_server.tool()
def modify_group_member_role(group_id: str, user_id: str, group_role_id: str) -> dict[str, Any]:
    """Change the group role of a member that already has a role assigned.
    Requires the caller's group role to carry the 'group.role.modify'
    permission."""
    return modify_group_member_role_impl(group_id, user_id, group_role_id)


@mcp_server.tool()
def remove_group_member_role(group_id: str, user_id: str) -> dict[str, Any]:
    """Remove the group role from a member. Requires the caller's group role
    to carry the 'group.role.modify' permission."""
    return remove_group_member_role_impl(group_id, user_id)


@mcp_server.tool()
def list_group_posts(
    group_id: str, page_number: int = 1, load_post_number: int = 20,
) -> dict[str, Any] | None:
    """List posts in a group (paginated). `group_id` is the opaque encrypted
    group id returned by `list_my_groups`. The caller must be a member of the
    group with the 'group.post.read' permission."""
    return list_group_posts_impl(group_id, page_number, load_post_number)


@mcp_server.tool()
def list_global_posts(
    page_number: int = 1, load_post_number: int = 20,
) -> dict[str, Any] | None:
    """List global posts (posts not scoped to any group), paginated."""
    return list_global_posts_impl(page_number, load_post_number)


@mcp_server.tool()
def create_task(
    group_id: str,
    issue_key: str,
    summary: str,
    description: str | None = None,
    task_type: str = "TASK",
    status: str = "TODO",
    priority: str = "MEDIUM",
    reporter_id: str | None = None,
    assignee_id: str | None = None,
    parent_task_id: str | None = None,
    story_points: int | None = None,
    sprint_id: str | None = None,
) -> dict[str, str]:
    """Create a task in a group. `group_id`/`reporter_id`/`assignee_id`/
    `parent_task_id` are opaque encrypted ids, `sprint_id` is a plain UUID.
    Requires the caller's group role to carry the 'group.task.create'
    permission."""
    return create_task_impl(
        group_id, issue_key, summary, description, task_type, status, priority,
        reporter_id, assignee_id, parent_task_id, story_points, sprint_id,
    )


@mcp_server.tool()
def modify_task(
    group_id: str,
    task_id: str,
    summary: str | None = None,
    description: str | None = None,
    task_type: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    assignee_id: str | None = None,
    reporter_id: str | None = None,
    story_points: int | None = None,
    due_at: datetime | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    is_archived: bool | None = None,
    sprint_id: str | None = None,
    unassign_sprint: bool = False,
) -> dict[str, Any]:
    """Modify a task's fields. Only provided fields are changed. Requires the
    caller's group role to carry the 'group.task.modify' permission."""
    return modify_task_impl(
        group_id, task_id, summary, description, task_type, status, priority,
        assignee_id, reporter_id, story_points, due_at, started_at, completed_at,
        is_archived, sprint_id, unassign_sprint,
    )


@mcp_server.tool()
def delete_task(group_id: str, task_id: str) -> dict[str, Any]:
    """Delete a task. Requires the caller's group role to carry the
    'group.task.delete' permission."""
    return delete_task_impl(group_id, task_id)


@mcp_server.tool()
def get_task(group_id: str, task_id: str) -> dict[str, Any]:
    """Get a single task's details. Requires the caller's group role to carry
    the 'group.task.read' permission."""
    return get_task_impl(group_id, task_id)


@mcp_server.tool()
def list_tasks(
    group_id: str,
    page_number: int = 1,
    load_task_number: int = 20,
    scope: Literal["all", "assigned_to_me", "reported_by_me"] = "all",
    sprint_id: str | None = None,
    backlog_only: bool = False,
    include_archived: bool = False,
) -> dict[str, Any]:
    """List tasks in a group (paginated), optionally filtered by sprint or
    limited to the backlog (tasks with no sprint). Archived tasks (e.g. done
    tasks auto-archived when their sprint was closed) are excluded unless
    include_archived=True. Requires the caller's group role to carry the
    'group.task.read' permission."""
    return list_tasks_impl(
        group_id, page_number, load_task_number, scope, sprint_id, backlog_only,
        include_archived)


@mcp_server.tool()
def create_sprint(
    group_id: str,
    sprint_name: str,
    start_date: datetime,
    end_date: datetime,
    sprint_goal: str | None = None,
) -> dict[str, str]:
    """Create a sprint in a group. Requires the caller's group role to carry
    the 'group.sprint.create' permission."""
    return create_sprint_impl(group_id, sprint_name, start_date, end_date, sprint_goal)


@mcp_server.tool()
def modify_sprint(
    group_id: str,
    sprint_id: str,
    sprint_name: str | None = None,
    sprint_goal: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict[str, Any]:
    """Modify a sprint's fields. Requires the caller's group role to carry the
    'group.sprint.modify' permission."""
    return modify_sprint_impl(group_id, sprint_id, sprint_name, sprint_goal, start_date, end_date)


@mcp_server.tool()
def delete_sprint(group_id: str, sprint_id: str) -> dict[str, Any]:
    """Delete a sprint. Requires the caller's group role to carry the
    'group.sprint.delete' permission."""
    return delete_sprint_impl(group_id, sprint_id)


@mcp_server.tool()
def start_sprint(group_id: str, sprint_id: str) -> dict[str, Any]:
    """Start a sprint (PLANNED -> ACTIVE). Requires the caller's group role to
    carry the 'group.sprint.start' permission."""
    return start_sprint_impl(group_id, sprint_id)


@mcp_server.tool()
def close_sprint(group_id: str, sprint_id: str) -> dict[str, Any]:
    """Close a sprint (ACTIVE -> CLOSED). Not-yet-done tasks are unassigned back
    to the backlog; done tasks stay attached to the sprint as an archive.
    Requires the caller's group role to carry the 'group.sprint.close'
    permission."""
    return close_sprint_impl(group_id, sprint_id)


@mcp_server.tool()
def get_sprint(group_id: str, sprint_id: str) -> dict[str, Any]:
    """Get a single sprint's details. Requires the caller's group role to
    carry the 'group.sprint.read' permission."""
    return get_sprint_impl(group_id, sprint_id)


@mcp_server.tool()
def list_sprints(group_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """List a group's sprints, newest start date first. Requires the caller's
    group role to carry the 'group.sprint.read' permission."""
    return list_sprints_impl(group_id, limit)


@mcp_server.tool()
def list_files(
    scope: str = "private",
    group_id: str | None = None,
    folder_id: str | None = None,
    offset: int = 0,
    limit: int = 20,
) -> dict[str, Any]:
    """List files. `scope` is 'private' (the caller's own files) or 'group'
    (requires `group_id`, an opaque encrypted group id; the caller must be a
    member). `folder_id` optionally filters to one folder."""
    return list_files_impl(scope, group_id, folder_id, offset, limit)


@mcp_server.tool()
def get_file_metadata(file_id: str) -> dict[str, Any]:
    """Get a file's metadata. `file_id` is the opaque encrypted file id. The
    caller must own the file or have view access via group/user share."""
    return get_file_metadata_impl(file_id)


@mcp_server.tool()
def delete_file(file_id: str) -> dict[str, Any]:
    """Move a file to trash. The caller must own the file or have delete
    access via group/user share."""
    return delete_file_impl(file_id)


@mcp_server.tool()
def share_file_with_group(
    file_id: str,
    group_id: str,
    can_view: bool = True,
    can_download: bool = True,
    can_edit: bool = False,
    can_delete: bool = False,
    can_share: bool = False,
    expiration_date: str | None = None,
) -> dict[str, Any]:
    """Share a file with a group. The caller must own the file or already hold
    the capabilities being granted (no privilege escalation via delegation)."""
    return share_file_with_group_impl(
        file_id, group_id, can_view, can_download, can_edit, can_delete, can_share, expiration_date,
    )


@mcp_server.tool()
def revoke_group_share(file_id: str, group_id: str) -> dict[str, Any]:
    """Revoke a file's share with a group."""
    return revoke_group_share_impl(file_id, group_id)


@mcp_server.tool()
def list_group_shares(file_id: str) -> dict[str, Any]:
    """List the groups a file is shared with."""
    return list_group_shares_impl(file_id)


@mcp_server.tool()
def share_file_with_user(
    file_id: str,
    user_id: str,
    can_view: bool = True,
    can_download: bool = True,
    can_edit: bool = False,
    can_delete: bool = False,
    can_share: bool = False,
    expiration_date: str | None = None,
) -> dict[str, Any]:
    """Share a file with another user (`user_id` is their opaque encrypted
    id). The caller must own the file or already hold the capabilities being
    granted (no privilege escalation via delegation)."""
    return share_file_with_user_impl(
        file_id, user_id, can_view, can_download, can_edit, can_delete, can_share, expiration_date,
    )


@mcp_server.tool()
def revoke_user_share(file_id: str, user_id: str) -> dict[str, Any]:
    """Revoke a file's share with a user."""
    return revoke_user_share_impl(file_id, user_id)


@mcp_server.tool()
def list_user_shares(file_id: str) -> dict[str, Any]:
    """List the users a file is shared with."""
    return list_user_shares_impl(file_id)


@mcp_server.tool()
def create_minutes(
    group_id: str,
    subject: str,
    meeting_date: datetime,
    minute_taker_id: str,
    location: str | None = None,
    calendar_event_id: str | None = None,
) -> dict[str, str]:
    """Create a meeting minutes (jegyzőkönyv) header in DRAFT status. The minute
    taker (`minute_taker_id`) is mandatory and must be an active group member
    whose role carries 'group.minutes.modify'. `group_id`/`minute_taker_id` are
    opaque encrypted ids, `calendar_event_id` is a plain UUID (the calendar
    domain has no id encoding). Requires the caller's group role to carry the
    'group.minutes.create' permission."""
    return create_minutes_impl(group_id, subject, meeting_date, minute_taker_id, location, calendar_event_id)


@mcp_server.tool()
def modify_minutes(
    group_id: str,
    minutes_id: str,
    subject: str | None = None,
    location: str | None = None,
    meeting_date: datetime | None = None,
    calendar_event_id: str | None = None,
    minute_taker_id: str | None = None,
) -> dict[str, Any]:
    """Modify a meeting minutes header's fields. Only allowed while the record
    is in DRAFT status. Requires the caller's group role to carry the
    'group.minutes.modify' permission."""
    return modify_minutes_impl(
        group_id, minutes_id, subject, location, meeting_date, calendar_event_id, minute_taker_id)


@mcp_server.tool()
def delete_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Delete a meeting minutes record (soft delete: it goes to the trash and
    can be restored with `restore_deleted_minutes` for 30 days, after which it
    is permanently removed). Not allowed while it is in PENDING_APPROVAL
    status - recall it first. Every delete is written to the minutes audit log.
    Requires the caller's group role to carry the 'group.minutes.delete'
    permission."""
    return delete_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def restore_deleted_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Restore a deleted meeting minutes record from the trash (within the
    30-day retention window; this is NOT the version restore - see
    `restore_minutes_version`). Requires the caller's group role to carry the
    'group.minutes.delete' permission."""
    return restore_deleted_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def list_minutes_trash(group_id: str, page_number: int = 1, load_number: int = 20) -> dict[str, Any]:
    """List a group's deleted meeting minutes (paginated, most recently
    deleted first) with `deleted_at` and `restorable_until`. Requires the
    caller's group role to carry the 'group.minutes.delete' permission."""
    return list_minutes_trash_impl(group_id, page_number, load_number)


@mcp_server.tool()
def archive_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Archive a meeting minutes record: it disappears from the default list
    and becomes read-only until `unarchive_minutes` (this is a reversible
    flag, not the ARCHIVED version status). Not allowed while PENDING_APPROVAL.
    Requires the caller's group role to carry the 'group.minutes.archive'
    permission."""
    return archive_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def unarchive_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Undo the archiving of a meeting minutes record. Requires the caller's
    group role to carry the 'group.minutes.archive' permission."""
    return unarchive_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def add_minutes_tags(group_id: str, minutes_id: str, tags: list[str]) -> dict[str, Any]:
    """Add free-text tags to a meeting minutes record (max 10 per record, 50
    characters each, case-insensitive, existing tags are skipped). Works in any
    status. Returns the record's current tags. Requires the caller's group role
    to carry the 'group.minutes.modify' permission."""
    return add_minutes_tags_impl(group_id, minutes_id, tags)


@mcp_server.tool()
def remove_minutes_tags(group_id: str, minutes_id: str, tags: list[str]) -> dict[str, Any]:
    """Remove tags from a meeting minutes record (unknown tags are ignored).
    Returns the record's current tags. Requires the caller's group role to
    carry the 'group.minutes.modify' permission."""
    return remove_minutes_tags_impl(group_id, minutes_id, tags)


@mcp_server.tool()
def list_minutes_tags(group_id: str) -> dict[str, Any]:
    """List the tags used on a group's (non-deleted) meeting minutes with
    usage counts - for autocomplete and filtering (`list_minutes` `tag`).
    Requires the caller's group role to carry the 'group.minutes.read'
    permission."""
    return list_minutes_tags_impl(group_id)


@mcp_server.tool()
def get_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Get a meeting minutes record with its agenda items (with nested action
    items), participants, and attachments. Requires the caller's group role to
    carry the 'group.minutes.read' permission."""
    return get_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def list_minutes(
    group_id: str,
    page_number: int = 1,
    load_number: int = 20,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    tag: str | None = None,
    archived: bool | None = False,
    calendar_event_id: str | None = None,
) -> dict[str, Any]:
    """List a group's meeting minutes (paginated), newest meeting date first,
    optionally filtered by status (DRAFT/PENDING_APPROVAL/APPROVED/ARCHIVED),
    a meeting-date range, a `tag` or a linked `calendar_event_id` (plain UUID -
    "which minutes belong to this calendar event"). By default archived minutes are hidden
    (`archived=false`); pass `archived=true` for only the archived ones or
    `archived=null` for all. Deleted minutes never appear here (see
    `list_minutes_trash`). Requires the caller's group role to carry the
    'group.minutes.read' permission."""
    return list_minutes_impl(
        group_id, page_number, load_number, status, date_from, date_to, tag, archived, calendar_event_id)


@mcp_server.tool()
def create_agenda_item(
    group_id: str,
    minutes_id: str,
    sort_order: int,
    title: str,
    content_html: str | None = None,
    presenter_id: str | None = None,
) -> dict[str, str]:
    """Add an agenda item to a meeting minutes record (DRAFT only).
    `content_html` is a single free rich text HTML field (Word-document-like
    editing - server re-sanitizes on save; only a small allowlist of tags
    survives) - may embed `@mention` (`<span data-mention-type="user"
    data-mention-id="...">`) chips, which trigger a notification to the
    mentioned user. To create a real task from this agenda item's content,
    call `create_task` directly - there is no separate structured action item
    entity. Requires the caller's group role to carry the
    'group.minutes.modify' permission."""
    return create_agenda_item_impl(group_id, minutes_id, sort_order, title, content_html, presenter_id)


@mcp_server.tool()
def modify_agenda_item(
    group_id: str,
    agenda_item_id: str,
    sort_order: int | None = None,
    title: str | None = None,
    content_html: str | None = None,
    presenter_id: str | None = None,
) -> dict[str, Any]:
    """Modify an agenda item's fields (DRAFT only). Requires the caller's
    group role to carry the 'group.minutes.modify' permission."""
    return modify_agenda_item_impl(group_id, agenda_item_id, sort_order, title, content_html, presenter_id)


@mcp_server.tool()
def delete_agenda_item(group_id: str, agenda_item_id: str) -> dict[str, Any]:
    """Delete an agenda item (DRAFT only). Requires the caller's group role to
    carry the 'group.minutes.modify' permission."""
    return delete_agenda_item_impl(group_id, agenda_item_id)


@mcp_server.tool()
def add_minutes_participant(
    group_id: str,
    minutes_id: str,
    role: str,
    user_id: str | None = None,
    display_name: str | None = None,
    presence: str | None = None,
    attendance_mode: str | None = None,
    presence_note: str | None = None,
) -> dict[str, str]:
    """Add a participant to a meeting minutes record (DRAFT only). `role` is
    one of ATTENDEE, CHAIR, LEADER, MINUTE_TAKER, WITNESS. Provide `user_id`
    for a registered member or `display_name` for an external attendee (at
    least one is required). Optional attendance: `presence` (FULL/PARTIAL/
    ABSENT), `attendance_mode` (IN_PERSON/ONLINE, ignored when ABSENT) and a
    short `presence_note` (e.g. "from 10:30"). A registered member's current
    group role name is stored with the participant as a snapshot. Requires the
    caller's group role to carry the 'group.minutes.modify' permission."""
    return add_participant_impl(
        group_id, minutes_id, role, user_id, display_name, presence, attendance_mode, presence_note)


@mcp_server.tool()
def modify_minutes_participant(
    group_id: str,
    participant_id: str,
    role: str | None = None,
    display_name: str | None = None,
    presence: str | None = None,
    attendance_mode: str | None = None,
    presence_note: str | None = None,
) -> dict[str, Any]:
    """Modify a meeting minutes participant's role, display name or
    attendance (`presence` FULL/PARTIAL/ABSENT, `attendance_mode`
    IN_PERSON/ONLINE, `presence_note`) - DRAFT only. Omitted (null) fields stay
    unchanged; an empty string clears an attendance field. Requires the
    caller's group role to carry the 'group.minutes.modify' permission."""
    return modify_participant_impl(
        group_id, participant_id, role, display_name, presence, attendance_mode, presence_note)


@mcp_server.tool()
def remove_minutes_participant(group_id: str, participant_id: str) -> dict[str, Any]:
    """Remove a participant from a meeting minutes record (DRAFT only).
    Requires the caller's group role to carry the 'group.minutes.modify'
    permission."""
    return remove_participant_impl(group_id, participant_id)


@mcp_server.tool()
def link_minutes_attachment(
    group_id: str, minutes_id: str, file_id: str, label: str | None = None,
) -> dict[str, str]:
    """Attach an already-uploaded file (via the regular files upload flow) to
    a meeting minutes record - allowed regardless of status. `file_id` is the
    opaque encrypted file id returned by the files upload endpoints. Requires
    the caller's group role to carry the 'group.minutes.attachment.manage'
    permission."""
    return link_attachment_impl(group_id, minutes_id, file_id, label)


@mcp_server.tool()
def unlink_minutes_attachment(group_id: str, attachment_id: str) -> dict[str, Any]:
    """Remove a meeting minutes attachment link (does not delete the
    underlying file). Requires the caller's group role to carry the
    'group.minutes.attachment.manage' permission."""
    return unlink_attachment_impl(group_id, attachment_id)


@mcp_server.tool()
def export_minutes_pdf(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Render a meeting minutes record to PDF, save it into the files module
    (scope=group), and auto-attach it to the record. Idempotent: if the
    record's content is unchanged since a previous export that is still
    attached, that file is returned instead of creating a new one
    (`cached: true`). Returns the file's opaque encrypted id, downloadable
    via the regular files endpoints. Requires the caller's group role to
    carry the 'group.minutes.read' permission."""
    return export_minutes_pdf_impl(group_id, minutes_id)


@mcp_server.tool()
def finalize_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Close a meeting minutes record for witness review (DRAFT ->
    PENDING_APPROVAL). Requires at least one WITNESS participant to already be
    assigned. Requires the caller's group role to carry the
    'group.minutes.finalize' permission."""
    return finalize_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def cast_witness_vote(
    group_id: str, minutes_id: str, decision: Literal["APPROVE", "REJECT"], reason: str | None = None,
) -> dict[str, Any]:
    """Cast a witness approval or rejection on a PENDING_APPROVAL meeting
    minutes record. The caller must both hold the caller-role permission
    'group.minutes.approve' AND be listed as a WITNESS participant on this
    specific record - a record-level check the service layer enforces in
    addition to the group-role permission. APPROVE flips the record to
    APPROVED only once every witness has approved; REJECT immediately resets
    the record to DRAFT and all witnesses to PENDING."""
    return cast_witness_vote_impl(group_id, minutes_id, decision, reason)


@mcp_server.tool()
def revise_minutes(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Create a new DRAFT version of an APPROVED meeting minutes record,
    cloning its agenda items/action items/participants/attachments; the old
    version is archived (ARCHIVED). Requires the caller's group role to carry
    the 'group.minutes.modify' permission."""
    return revise_minutes_impl(group_id, minutes_id)


@mcp_server.tool()
def recall_minutes(group_id: str, minutes_id: str, notify: bool = True) -> dict[str, Any]:
    """Withdraw a finalized (PENDING_APPROVAL) meeting minutes record back to
    DRAFT - the way out when the review is stuck (e.g. a witness lost the
    needed permission). All witnesses are reset to PENDING; with `notify`
    (default true) the registered witnesses (except the caller) are told their
    vote no longer counts. Requires the caller's group role to carry the
    'group.minutes.finalize' permission."""
    return recall_minutes_impl(group_id, minutes_id, notify)


@mcp_server.tool()
def list_witness_candidates(
    group_id: str, minutes_id: str | None = None, query: str = "", limit: int = 20,
) -> dict[str, Any]:
    """List the group members who can be added as a witness (WITNESS) to a
    meeting minutes record: active members whose role carries both
    'group.minutes.read' and 'group.minutes.approve'. With `minutes_id` the
    minute taker is excluded and `participant_id` is set when the member is
    already a participant - use participant modify to turn them into a
    witness; without it (e.g. while reviewing an import, before the record
    exists) the list is group-level. Requires the caller's group role to carry
    the 'group.minutes.modify' permission."""
    return list_witness_candidates_impl(group_id, minutes_id, query, limit)


@mcp_server.tool()
def list_minute_taker_candidates(
    group_id: str, minutes_id: str | None = None, query: str = "", limit: int = 20,
) -> dict[str, Any]:
    """List the group members who can be chosen as the minute taker
    (jegyzőkönyvvezető): active members whose role carries
    'group.minutes.modify'. With `minutes_id` the record's current witnesses
    are excluded (a witness cannot be the minute taker). Requires the caller's
    group role to carry the 'group.minutes.read' permission."""
    return list_minute_taker_candidates_impl(group_id, minutes_id, query, limit)


@mcp_server.tool()
def list_all_pending_witness_minutes(page_number: int = 1, load_number: int = 20) -> dict[str, Any]:
    """List the PENDING_APPROVAL meeting minutes records waiting for the
    caller's vote across ALL groups (a global to-do view; newest meeting
    first, paginated). Only groups where the caller is currently an active
    member whose role carries both 'group.minutes.read' and
    'group.minutes.approve' are included."""
    return list_all_pending_witness_minutes_impl(page_number, load_number)


@mcp_server.tool()
def list_pending_witness_minutes(
    group_id: str, page_number: int = 1, load_number: int = 20,
) -> dict[str, Any]:
    """List the PENDING_APPROVAL meeting minutes records where the caller is a
    witness who has not voted yet (newest meeting first, paginated). Requires
    the caller's group role to carry the 'group.minutes.approve' permission."""
    return list_pending_witness_minutes_impl(group_id, page_number, load_number)


@mcp_server.tool()
def list_minutes_versions(group_id: str, minutes_id: str) -> dict[str, Any]:
    """List every version of a meeting minutes record (newest first). Any
    version's `minutes_id` can be passed; each item carries its `version`,
    `status` and `root_minutes_id`. Requires the caller's group role to carry
    the 'group.minutes.read' permission."""
    return list_minutes_versions_impl(group_id, minutes_id)


@mcp_server.tool()
def restore_minutes_version(group_id: str, minutes_id: str) -> dict[str, Any]:
    """Create a new DRAFT version from the content of an ARCHIVED version of a
    meeting minutes record (agenda items, participants, attachments are
    cloned). The archived version is left untouched; a currently APPROVED
    version is archived, and the request is rejected while a DRAFT or
    PENDING_APPROVAL version is in progress. Requires the caller's group role
    to carry the 'group.minutes.modify' permission."""
    return restore_minutes_version_impl(group_id, minutes_id)


@mcp_server.tool()
def analyze_minutes_import(group_id: str, file_id: str) -> dict[str, Any]:
    """Run AI-assisted field extraction on an already-uploaded .docx/PDF
    meeting minutes document (`file_id`, opaque encrypted) and return a
    structured proposal (subject/meeting date/location/participants/agenda
    items, each with a single free-text `content`) for human review - this
    never writes to the database. Requires the 'MINUTES_AI_IMPORT_ENABLED'
    feature flag to be on server-side, and the caller's group role to carry
    the 'group.minutes.create' permission. To persist a reviewed/edited
    proposal, call `create_minutes` and the agenda item/participant tools
    with the confirmed values - there is no single "confirm" MCP tool."""
    return analyze_minutes_import_impl(group_id, file_id)


@mcp_server.tool()
def list_calendar_attendance_candidates(
    group_id: str, minutes_id: str, calendar_event_id: str | None = None,
) -> dict[str, Any]:
    """List a calendar event's invitees, RSVP-ers and marked attendees as
    candidates for the meeting minutes' participant list - read-only, writes
    nothing to the database. `calendar_event_id` is a plain UUID; when omitted,
    the event linked to the minutes is used. The event must belong to the same
    group. Each candidate carries `invitation_status` (PENDING/ACCEPTED/
    DECLINED), `rsvp_status` (GOING/NOT_GOING/MAYBE), `attended` and
    `attendance_note` (if manually marked), `group_role_name`,
    `suggested_presence` (FULL/ABSENT from the attendance mark) and
    `already_participant`. Follow up with `confirm_participants_from_event` and
    only the user-selected subset. Requires the caller's group role to carry
    the 'group.minutes.modify' permission."""
    return list_calendar_attendance_candidates_impl(group_id, minutes_id, calendar_event_id)


@mcp_server.tool()
def confirm_participants_from_event(
    group_id: str,
    minutes_id: str,
    selected_user_ids: list[str] | None = None,
    participants: list[EventParticipantSelectionIn] | None = None,
) -> dict[str, Any]:
    """Add exactly the given users as participants - typically a
    human-reviewed subset of `list_calendar_attendance_candidates`'s result.
    `participants` sets per person the `role` (default ATTENDEE), `presence`
    (FULL/PARTIAL/ABSENT), `attendance_mode` (IN_PERSON/ONLINE) and
    `presence_note`; a missing `presence` is prefilled from the linked event's
    attendance mark. `selected_user_ids` (opaque encrypted ids) is the legacy
    form and adds ATTENDEEs. Each member's group role name is stored as a
    snapshot. Already-listed participants are skipped, no duplication.
    Requires the caller's group role to carry the 'group.minutes.modify'
    permission."""
    return confirm_participants_from_event_impl(group_id, minutes_id, selected_user_ids, participants)
