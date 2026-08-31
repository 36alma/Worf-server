from typing import Any
from uuid import UUID

from schemas.JSON.group.group import GroupSchemas
from services.group.utils.get.group_description import GetGroupDescription
from services.group.utils.get.group_id import GroupID
from services.group.utils.get.group_name import GetGroupName
from services.group.utils.get.member.group_member_all_group_from_user_id import (
    GetGroupMemberAllGroupFromUserID,
)
from services.group.utils.get.member.group_member_len_from_group_id import (
    GetGroupMemberLenFromGroupID,
)
from services.mcp.access_control import (
    ensure_global_permission,
    ensure_group_member,
    ensure_group_read_access,
    ensure_scope,
)
from services.mcp.auth import require_mcp_identity
from services.post.post import PostServices


def list_my_groups_impl() -> list[dict[str, str | int | None]]:
    identity = require_mcp_identity()
    group_ids = GetGroupMemberAllGroupFromUserID(
        ip=identity.ip, user_id=identity.user_id, raise_if_empty=False,
    )
    groups: list[dict[str, str | int | None]] = []
    for group_id in group_ids:
        name = GetGroupName(ip=identity.ip, group_id=group_id)
        if name:
            groups.append(
                GroupSchemas(
                    id=GroupID().encode(group_id),
                    name=name,
                    description=GetGroupDescription(ip=identity.ip, group_id=group_id),
                    member_number=GetGroupMemberLenFromGroupID(ip=identity.ip, group_id=group_id),
                ).to_dict()
            )
    return groups


def get_group_impl(group_id: str) -> dict[str, str | int | None]:
    identity = require_mcp_identity()
    gid: UUID = GroupID().decode(group_id)
    # Membership gate happens before any data fetch, so a non-member gets the
    # same PermissionDeniedError whether group_id decodes to a real group or
    # not (no group-existence oracle).
    ensure_group_member(ip=identity.ip, group_id=gid, user_id=identity.user_id)
    return {
        "group_id": group_id,
        "group_name": GetGroupName(ip=identity.ip, group_id=gid),
        "description": GetGroupDescription(ip=identity.ip, group_id=gid),
        "member_number": GetGroupMemberLenFromGroupID(ip=identity.ip, group_id=gid),
    }


def list_group_posts_impl(
    group_id: str, page_number: int, load_post_number: int,
) -> dict[str, Any] | None:
    identity = require_mcp_identity()
    gid: UUID = GroupID().decode(group_id)
    # Mirrors @RequiredGroupPermissions('group.post.read') on
    # api/v1/group_route.py::getgrouppostpanel.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id,
        permission="group.post.read",
    )
    ensure_scope(identity, "group.post.read")
    return PostServices.GetPostPanel(
        ip=identity.ip, user_id=identity.user_id,
        page_number=page_number, load_post_number=load_post_number,
        scope="group", requester_group_id=gid,
    )


def list_global_posts_impl(page_number: int, load_post_number: int) -> dict[str, Any] | None:
    identity = require_mcp_identity()
    # Mirrors @RequiredPermissions('post.get.global') on
    # api/v1/global.py::getglobalpostpanel.
    ensure_global_permission(
        ip=identity.ip, user_id=identity.user_id, permission="post.get.global",
    )
    ensure_scope(identity, "post.get.global")
    return PostServices.GetPostPanel(
        ip=identity.ip, user_id=identity.user_id,
        page_number=page_number, load_post_number=load_post_number,
        scope="global",
    )
