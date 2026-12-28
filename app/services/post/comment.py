import asyncio
from typing import Literal
from uuid import UUID

from core import (
    MissingPrerequisites, PermissionDeniedError, ValidationError, logger,
)
from models.post.post_status import PostStatus
from schemas.JSON.post.postdb_schema import PostDBSCHEMA
from services.group.utils.get.member.group_member_all_group_from_user_id import (
    GetGroupMemberAllGroupFromUserID,
)
from services.notifiers import Notifiers
from services.post.post import PostServices
from services.post.utils.comment import (
    REACTIONS, CommentItem, CreateComment, DeleteComment, GetComments, GetPostReactionSummary,
    LoadComment, ModifyComment, RemoveReaction, SetReaction,
)
from services.post.utils.get.all import GetAllParameter
from services.post.utils.get.tag_id_cover import PostCommentIDCover
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_id_corver import UserID

Scope = Literal["global", "group"]


class PostCommentServices:
    """Hozzászólások és reakciók. A hozzáférés a bejegyzés láthatóságából öröklődik."""
    _PERMISSION_DELETE_OTHER_GLOBAL = "post.comment.delete.other.global"
    _GROUP_PERMISSION_DELETE_OTHER = "group.post.comment.delete.other"

    @staticmethod
    def decode_comment_id(ip: str, comment_id: str) -> UUID:
        return PostCommentIDCover().decode(ip=ip, tag_id_encrypted=comment_id)

    @classmethod
    def _load_post(
        cls, *, ip: str, user_id: UUID, post_id: UUID, scope: Scope,
        requester_group_id: UUID | None, need_published: bool,
    ) -> PostDBSCHEMA:
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        if scope == "group" and not isinstance(requester_group_id, UUID):
            raise MissingPrerequisites(ip=ip, message="A csoportos művelethez a requester_group_id kötelező.", extra={})
        if (scope == "global") != (db_post.is_global is True):
            raise ValidationError(
                ip=ip, message=f"A bejegyzés nem {'globális' if scope == 'global' else 'csoportos'}.", extra={"post_id": str(post_id)})
        user_groups = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)
        PostServices._validate_get_access(  # pyright: ignore[reportPrivateUsage]
            ip=ip, db_post=db_post, user_id=user_id, requester_group_id=requester_group_id,  # type: ignore[arg-type]
            user_groups=user_groups, post_id=post_id)
        if need_published and db_post.status != PostStatus.PUBLISHED.value:
            raise ValidationError(ip=ip, message="Csak publikált bejegyzéshez használható.", extra={"post_id": str(post_id)})
        return db_post

    @classmethod
    def _notify(
        cls, *, ip: str, commenter_id: UUID, db_post: PostDBSCHEMA, parent_author_id: UUID | None,
    ) -> None:
        """A bejegyzés szerzője, válasznál a hozzászólás szerzője is értesül (a kommentelő nem). Hiba nem akadály."""
        try:
            from conf.notifiers.structures.post.post_comment_created import PostCommentCreated
            commenter_name = GetUserFullName(ip=ip, user_id=commenter_id)
            targets: list[tuple[UUID, bool]] = []
            if parent_author_id is not None and parent_author_id != commenter_id:
                targets.append((parent_author_id, True))
            if db_post.author_id != commenter_id and db_post.author_id != parent_author_id:
                targets.append((db_post.author_id, False))
            for receiver_id, is_reply in targets:
                notifier = PostCommentCreated(
                    receiver_user_id=receiver_id, post_title=db_post.title,
                    commenter_name=commenter_name, is_reply=is_reply)
                notifier.with_context(
                    group_id=None if db_post.is_global else db_post.group_id, entity_type="post", entity_id=db_post.id, actor_user_id=commenter_id)
                asyncio.run(Notifiers(ip=ip, types=["push"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "commenter_id": str(commenter_id), "error_message": str(e)}, "Hozzászólás értesítés küldése sikertelen.")

    @classmethod
    def create_comment(
        cls, ip: str, user_id: UUID, post_id: UUID, content: str, parent_id: str | None = None,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> str:
        db_post = cls._load_post(
            ip=ip, user_id=user_id, post_id=post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=True)
        if not db_post.comments_enabled:
            raise ValidationError(ip=ip, message="Ennél a bejegyzésnél a hozzászólás ki van kapcsolva.", extra={"post_id": str(post_id)})
        decoded_parent = cls.decode_comment_id(ip, parent_id) if parent_id and parent_id.strip() else None
        parent_author_id = LoadComment(ip=ip, comment_id=decoded_parent).author_id if decoded_parent else None
        comment_id = CreateComment(
            ip=ip, post_id=post_id, author_id=user_id, content=content, parent_id=decoded_parent)
        cls._notify(ip=ip, commenter_id=user_id, db_post=db_post, parent_author_id=parent_author_id)
        return PostCommentIDCover().encode(comment_id)

    @classmethod
    def modify_comment(
        cls, ip: str, user_id: UUID, comment_id: UUID, content: str,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> bool:
        ref = LoadComment(ip=ip, comment_id=comment_id)
        cls._load_post(
            ip=ip, user_id=user_id, post_id=ref.post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=True)
        if ref.author_id != user_id:
            raise PermissionDeniedError(ip=ip, message="Csak a saját hozzászólásod módosíthatod.", extra={})
        return ModifyComment(ip=ip, comment_id=comment_id, content=content)

    @classmethod
    def delete_comment(
        cls, ip: str, user_id: UUID, comment_id: UUID,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> bool:
        """Törölheti: a hozzászólás szerzője, a bejegyzés szerzője, vagy a `*.comment.delete.other` jog birtokosa."""
        ref = LoadComment(ip=ip, comment_id=comment_id)
        db_post = cls._load_post(
            ip=ip, user_id=user_id, post_id=ref.post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=False)
        if user_id not in (ref.author_id, db_post.author_id):
            if scope == "global":
                allowed = PostServices._has_global_permission(  # pyright: ignore[reportPrivateUsage]
                    ip=ip, user_id=user_id, permission_name=cls._PERMISSION_DELETE_OTHER_GLOBAL)
            else:
                allowed = PostServices._has_group_permission(  # pyright: ignore[reportPrivateUsage]
                    ip=ip, user_id=user_id, group_id=requester_group_id,  # type: ignore[arg-type]
                    group_permission_name=cls._GROUP_PERMISSION_DELETE_OTHER)
            if not allowed:
                raise PermissionDeniedError(ip=ip, message="Nincs jogosultságod más hozzászólásának törlésére.", extra={})
        return DeleteComment(ip=ip, comment_id=comment_id, user_id=user_id)

    @classmethod
    def _present(cls, ip: str, item: CommentItem, user_id: UUID) -> dict[str, object]:
        user_cover = UserID()
        cover = PostCommentIDCover()
        return {
            "comment_id": cover.encode(item.id),
            "author": None if item.author_id is None else {
                "id": user_cover.encode(item.author_id), "name": GetUserFullName(ip=ip, user_id=item.author_id)},
            "is_mine": item.author_id == user_id,
            "content": item.content,
            "deleted": item.deleted,
            "created_at": item.created_at,
            "edited_at": item.edited_at,
            "reactions": item.reactions,
            "my_reactions": item.my_reactions,
            "replies": [cls._present(ip, reply, user_id) for reply in item.replies],
        }

    @classmethod
    def get_comments(
        cls, ip: str, user_id: UUID, post_id: UUID, page_number: int, limit: int,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> dict[str, object]:
        cls._load_post(
            ip=ip, user_id=user_id, post_id=post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=False)
        total, items = GetComments(
            ip=ip, post_id=post_id, user_id=user_id, page_number=page_number, limit=limit)
        return {
            "comments": [cls._present(ip, item, user_id) for item in items],
            "total_comments": total,
            "current_page": page_number,
        }

    @classmethod
    def set_reaction(
        cls, ip: str, user_id: UUID, post_id: UUID, comment_id: str | None, emoji: str, remove: bool,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> bool:
        cls._load_post(
            ip=ip, user_id=user_id, post_id=post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=True)
        decoded = cls.decode_comment_id(ip, comment_id) if comment_id and comment_id.strip() else None
        if remove:
            return RemoveReaction(ip=ip, user_id=user_id, post_id=post_id, comment_id=decoded, emoji=emoji)
        return SetReaction(ip=ip, user_id=user_id, post_id=post_id, comment_id=decoded, emoji=emoji)

    @classmethod
    def get_post_reactions(
        cls, ip: str, user_id: UUID, post_id: UUID,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> dict[str, object]:
        cls._load_post(
            ip=ip, user_id=user_id, post_id=post_id, scope=scope,
            requester_group_id=requester_group_id, need_published=False)
        counts, mine = GetPostReactionSummary(ip=ip, user_id=user_id, post_id=post_id)
        return {"reactions": counts, "my_reactions": mine, "available": list(REACTIONS)}


__all__ = ["PostCommentServices"]
