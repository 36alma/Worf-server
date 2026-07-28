from typing import Any

from mcp.server.fastmcp import FastMCP

from services.mcp.read_tools import (
    get_group_impl,
    list_global_posts_impl,
    list_group_posts_impl,
    list_my_groups_impl,
)

mcp_server = FastMCP(
    name="Worf API",
    instructions=(
        "Worf API MCP server. Provides access to task management, "
        "group management, user management and other Worf features."
    ),
)


@mcp_server.tool()
def health_check() -> str:
    """Check if the MCP server is running."""
    return "ok"


@mcp_server.tool()
def add(a: float, b: float) -> float:
    """Add two numbers together."""
    return a + b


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
