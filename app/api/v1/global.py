from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit

from core import (
    AuthenticationError,
    MissingPrerequisites,
    PermissionDeniedError,
)
from schemas.IN import (
    CreateGroupCalendarEvent,
    CreatePost,
    CreatePostCategory,
    DeleteGlobalGroupCalendarEvent,
    DeletePost,
    DeletePostCategory,
    GetPost,
    GetPostCategory,
    GetPostPanel,
    PinPost,
    ReviewPost,
    RejectPost,
    GetPendingReviews,
    GetPostRevisions,
    GetPostRevision,
    RestorePostRevision,
    CreatePostComment,
    ModifyPostComment,
    DeletePostComment,
    GetPostComments,
    SetPostReaction,
    GetPostReactions,
    ReadPost,
    GetUnreadCount,
    GetPostReaders,
    CreatePostTag,
    DeletePostTag,
    GetPostTag,
    PurgePost,
    RestorePost,
    ModifyPost,
    ModifyGroupCalendarEvent,
    ModifyPostCategory,
)
from services.auth.token.access import AccessTokenUserID
from services.group import Group
from services.permissions import RequiredPermissions
from services.post.comment import PostCommentServices
from services.post.post import PostServices
from services.post.review import PostReviewServices
from services.post.revision import PostRevisionServices
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.user.utils.get.user_id_corver import UserID
from utils import GetIP

app = APIRouter(
    prefix="/v1/global",
    tags=["Global"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Global_Api:
    def __init__(self) -> None:
        self.GROUP = Group()
        self.POST = PostServices()
        self.COMMENT = PostCommentServices()
        self.REVISION = PostRevisionServices()
        self.REVIEW = PostReviewServices()
        self._register_api_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    @staticmethod
    def _decode_optional_user_id(ip: str, raw_value: str | None):
        if raw_value is None:
            return None
        if not isinstance(raw_value, str) or not raw_value.strip(
        ):  # pyright: ignore[reportUnnecessaryIsInstance]
            return None
        return UserID().decode(raw_value)

    def _decode_optional_tag_id(self, ip: str, raw_value: str | None):
        if raw_value is None or not raw_value.strip():
            return None
        return self.POST.decode_tag_ids(ip=ip, tag_ids=[raw_value])[0]

    def _register_api_routes(self) -> None:
        self._register_calendar_routes()
        self._register_post_routes()
        self._register_category_routes()
        self._register_post_lifecycle_routes()
        self._register_tag_routes()
        self._register_read_routes()
        self._register_comment_routes()
        self._register_reaction_routes()
        self._register_revision_routes()
        self._register_review_author_routes()
        self._register_review_reviewer_routes()

    def _register_calendar_routes(self) -> None:
        @app.post("/calendar/event/create")
        @RequiredPermissions("global.calendar.event.create")
        def createglobalgroupcalendarevent(user: CreateGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return self.GROUP.creategroupcalendarevent(ip=ip, group=user, force_global=True)

        @app.post("/calendar/event/modify")
        @RequiredPermissions("global.calendar.event.modify")
        def modifyglobalgroupcalendarevent(user: ModifyGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return self.GROUP.modifygroupcalendarevent(ip=ip, group=user, force_global=True)

        @app.post("/calendar/event/delete")
        @RequiredPermissions("global.calendar.event.delete")
        def deleteglobalgroupcalendarevent(user: DeleteGlobalGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return self.GROUP.deleteglobalgroupcalendarevent(ip=ip, group=user)

    def _register_post_routes(self) -> None:
        @app.post("/post/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.create.global")
        def createglobalpost(user: CreatePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            if not isinstance(user.category_id, str) or not user.category_id.strip():
                raise MissingPrerequisites(
                    ip=ip,
                    message="A globális bejegyzés létrehozásához a category_id kötelező.",
                )
            category_id = PostCategoryIDCover().decode(user.category_id)
            post_id = self.POST.create_post(
                ip=ip, user_id=user_id, title=user.title, content=user.content,
                is_global=True, group_id=None, category_id=category_id, status=user.status,
                tag_ids=self.POST.decode_tag_ids(ip=ip, tag_ids=user.tag_ids),
                publish_at=user.publish_at,
                expires_at=user.expires_at, comments_enabled=user.comments_enabled,
                links=self.POST.decode_links(ip=ip, links=[(link.type, link.id) for link in user.links]),
            )
            return {"post_id": post_id, "is_global": True, "status": user.status}

        @app.post("/post/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.delete.global")
        def deleteglobalpost(user: DeletePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.POST.delete_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="global",
            )
            return {"deleted": deleted, "scope": "global"}

        @app.post("/post/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.modify.global")
        def modifyglobalpost(user: ModifyPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            category_id = None
            if isinstance(user.category_id, str) and user.category_id.strip():
                category_id = PostCategoryIDCover().decode(user.category_id)
            changes = self.POST.modify_post(
                ip=ip, user_id=user_id, post_id=post_id, scope="global",
                title=user.title, content=user.content, is_global=user.is_global,
                category_id=category_id, author_id=self._decode_optional_user_id(ip=ip, raw_value=user.author_id),
                status=user.status,
                tag_ids=None if user.tag_ids is None else self.POST.decode_tag_ids(ip=ip, tag_ids=user.tag_ids),
                publish_at=user.publish_at,
                expires_at=user.expires_at, clear_expires_at=user.clear_expires_at,
                comments_enabled=user.comments_enabled,
                links=None if user.links is None else self.POST.decode_links(
                    ip=ip, links=[(link.type, link.id) for link in user.links]),
            )
            return {"post_id": user.post_id, "changes": changes, "scope": "global"}

        @app.post("/post/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpost(user: GetPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            post = self.POST.get_post(ip=ip, user_id=user_id, post_id=post_id)
            if not isinstance(post, dict) or post.get("post", {}).get("is_global") is not True:
                raise PermissionDeniedError(
                    ip=ip, message=f"A kért bejegyzés nem globális. (POST_ID:{post_id})",
                )
            return post

        @app.post("/post/panel", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostpanel(user: GetPostPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.GetPostPanel(
                ip=ip, user_id=user_id, page_number=user.page_number,
                load_post_number=user.load_post_number, scope="global", status=user.status,
                tag_id=self._decode_optional_tag_id(ip=ip, raw_value=user.tag_id),
            )

    def _register_post_lifecycle_routes(self) -> None:
        @app.post("/post/restore", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.restore.global")
        def restoreglobalpost(user: RestorePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            restored = self.POST.restore_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="global",
            )
            return {"restored": restored, "scope": "global"}

        @app.post("/post/purge", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.purge.global")
        def purgeglobalpost(user: PurgePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            purged = self.POST.purge_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="global",
            )
            return {"purged": purged, "scope": "global"}

        @app.post("/post/trash", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalposttrash(user: GetPostPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.get_trash(
                ip=ip, user_id=user_id, page_number=user.page_number,
                load_post_number=user.load_post_number, scope="global")

        @app.post("/post/pin", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.pin.global")
        def pinglobalpost(user: PinPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            pinned = self.POST.pin_post(
                ip=ip, user_id=user_id, post_id=post_id, pinned=user.pinned, scope="global")
            return {"post_id": user.post_id, "is_pinned": pinned, "scope": "global"}

    def _register_read_routes(self) -> None:
        @app.post("/post/read", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def readglobalpost(user: ReadPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            marked = self.POST.mark_read(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=p) for p in user.post_id])
            return {"marked": marked, "scope": "global"}

        @app.post("/post/unread-count", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def unreadglobalpostcount(user: GetUnreadCount, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"unread": self.POST.get_unread_count(ip=ip, user_id=user_id, scope="global"), "scope": "global"}

        @app.post("/post/readers", dependencies=[Depends(rate_limit(60, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostreaders(user: GetPostReaders, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.get_readers(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit, scope="global")

    def _register_comment_routes(self) -> None:
        @app.post("/post/comment/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.comment.create.global")
        def createglobalpostcomment(user: CreatePostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"comment_id": self.COMMENT.create_comment(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                content=user.content, parent_id=user.parent_id)}

        @app.post("/post/comment/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.comment.create.global")
        def modifyglobalpostcomment(user: ModifyPostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"modified": self.COMMENT.modify_comment(
                ip=ip, user_id=user_id, comment_id=self.COMMENT.decode_comment_id(ip, user.comment_id),
                content=user.content)}

        @app.post("/post/comment/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.get.global")
        def deleteglobalpostcomment(user: DeletePostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"deleted": self.COMMENT.delete_comment(
                ip=ip, user_id=user_id, comment_id=self.COMMENT.decode_comment_id(ip, user.comment_id))}

        @app.post("/post/comment/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostcomments(user: GetPostComments, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.COMMENT.get_comments(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit)

    def _register_reaction_routes(self) -> None:
        @app.post("/post/reaction/set", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.comment.create.global")
        def setglobalpostreaction(user: SetPostReaction, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"added": self.COMMENT.set_reaction(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                comment_id=user.comment_id, emoji=user.emoji, remove=False)}

        @app.post("/post/reaction/remove", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.comment.create.global")
        def removeglobalpostreaction(user: SetPostReaction, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"removed": self.COMMENT.set_reaction(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                comment_id=user.comment_id, emoji=user.emoji, remove=True)}

        @app.post("/post/reaction/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostreactions(user: GetPostReactions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.COMMENT.get_post_reactions(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id))

    def _register_revision_routes(self) -> None:
        @app.post("/post/revision/list", dependencies=[Depends(rate_limit(60, 2))])
        @RequiredPermissions("post.get.global")
        def listglobalpostrevisions(user: GetPostRevisions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.REVISION.list_revisions(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit)

        @app.post("/post/revision/get", dependencies=[Depends(rate_limit(60, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostrevision(user: GetPostRevision, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.REVISION.get_revision(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                version=user.version)

        @app.post("/post/revision/restore", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.modify.global")
        def restoreglobalpostrevision(user: RestorePostRevision, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            changes = self.REVISION.restore_revision(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                version=user.version)
            return {"post_id": user.post_id, "changes": changes, "scope": "global"}

    def _register_review_author_routes(self) -> None:
        @app.post("/post/review/submit", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.modify.global")
        def submitglobalpostreview(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.submit(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id))}

        @app.post("/post/review/withdraw", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.modify.global")
        def withdrawglobalpostreview(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.withdraw(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id))}

    def _register_review_reviewer_routes(self) -> None:
        @app.post("/post/review/approve", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.review.global")
        def approveglobalpost(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.decide(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                approve=True, comment=None)}

        @app.post("/post/review/reject", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.review.global")
        def rejectglobalpost(user: RejectPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.decide(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                approve=False, comment=user.comment)}

        @app.post("/post/review/pending", dependencies=[Depends(rate_limit(60, 2))])
        @RequiredPermissions("post.review.global")
        def getglobalpendingreviews(user: GetPendingReviews, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.REVIEW.list_pending(ip=ip, page_number=user.page_number, limit=user.limit)

    def _register_tag_routes(self) -> None:
        @app.post("/post/tag/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.tag.manage.global")
        def createglobalposttag(user: CreatePostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"tag_id": self.POST.create_post_tag(ip=ip, name=user.name, group_id=None, created_by=user_id)}

        @app.post("/post/tag/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.tag.manage.global")
        def deleteglobalposttag(user: DeletePostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {"deleted": self.POST.delete_post_tag(ip=ip, tag_id=user.tag_id, group_id=None)}

        @app.post("/post/tag/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        def getglobalposttags(user: GetPostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {"tags": self.POST.get_post_tags(ip=ip, group_id=None)}

    def _register_category_routes(self) -> None:
        @app.post("/post/category/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.create.global")
        def createglobalpostcategory(user: CreatePostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            post_category_id = self.POST.create_post_category(
                ip=ip, name=user.name, description=user.description,
                created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
            )
            return {"post_category_id": post_category_id}

        @app.post("/post/category/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.modify.global")
        def modifyglobalpostcategory(user: ModifyPostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            changes = self.POST.modify_post_category(
                ip=ip, post_category_id=user.post_category_id,
                name=user.name, description=user.description,
                created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
            )
            return {"post_category_id": user.post_category_id, "changes": changes}

        @app.post("/post/category/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.delete.global")
        def deleteglobalpostcategory(user: DeletePostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {"deleted": self.POST.delete_post_category(ip=ip, post_category_id=user.post_category_id)}

        @app.post("/post/category/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.category.get.global")
        def getglobalpostcategory(user: GetPostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            return {
                "post_categories": self.POST.get_post_category(
                    ip=ip, post_category_id=user.post_category_id,
                    name=user.name, description=user.description,
                    created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
                    limit=user.limit,
                )
            }


Global_Api()
