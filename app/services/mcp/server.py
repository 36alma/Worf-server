from datetime import datetime
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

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
    create_sprint_impl,
    delete_sprint_impl,
    get_sprint_impl,
    list_sprints_impl,
    modify_sprint_impl,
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
        "global posts (read-only), and file management (list/metadata/delete/share)."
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
) -> dict[str, Any]:
    """List tasks in a group (paginated), optionally filtered by sprint or
    limited to the backlog (tasks with no sprint). Requires the caller's group
    role to carry the 'group.task.read' permission."""
    return list_tasks_impl(group_id, page_number, load_task_number, scope, sprint_id, backlog_only)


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
