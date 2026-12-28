from typing import Literal
from uuid import UUID

from core import MissingPrerequisites, PermissionDeniedError, ValidationError, logger
from schemas.JSON.post.postdb_schema import PostDBSCHEMA
from models.post.post_status import PostStatus
from services.notifiers import Notifiers
from services.permissions.utils.get_users_with_permission import GetUsersWithPermission
from services.post.post import PostServices
from services.post.utils.get.all import GetAllParameter
from services.post.utils.review import (
    DecideReview, GetGroupReviewers, GroupReviewSetting, ListPendingReviews, SubmitReview, WithdrawReview,
)
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_id_corver import UserID

Scope = Literal["global", "group"]


class PostReviewServices:
    """Bejegyzés jóváhagyási folyamat: beküldés → bírálat (jóváhagyás / elutasítás) vagy visszavonás."""
    _PERMISSION_REVIEW_GLOBAL = "post.review.global"
    _GROUP_PERMISSION_REVIEW = "group.post.review"

    @classmethod
    def _load_post(
        cls, *, ip: str, post_id: UUID, scope: Scope, requester_group_id: UUID | None,
    ) -> PostDBSCHEMA:
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        if scope == "group":
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(ip=ip, message="A csoportos művelethez a requester_group_id kötelező.", extra={})
            if db_post.is_global is not False or db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip, message="A bejegyzés nem a kérésben megadott csoporthoz tartozik.", extra={"post_id": str(post_id)})
        elif db_post.is_global is not True:
            raise ValidationError(ip=ip, message="A bejegyzés nem globális.", extra={"post_id": str(post_id)})
        return db_post

    @classmethod
    def _notify(cls, *, ip: str, notifier: object, db_post: PostDBSCHEMA, actor_id: UUID) -> None:
        """Hiba nem akadályozza a döntést/beküldést."""
        try:
            notifier.with_context(  # type: ignore[attr-defined]
                group_id=None if db_post.is_global else db_post.group_id, entity_type="post", entity_id=db_post.id, actor_user_id=actor_id)
            import asyncio
            asyncio.run(Notifiers(ip=ip, types=["push"], message_obj=notifier)())  # type: ignore[arg-type]
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "post_id": str(db_post.id), "error_message": str(e)}, "Review notification send failed.")

    @classmethod
    def _reviewers(cls, ip: str, db_post: PostDBSCHEMA) -> list[UUID]:
        if db_post.is_global or not isinstance(db_post.group_id, UUID):
            return GetUsersWithPermission(ip=ip, permission_name=cls._PERMISSION_REVIEW_GLOBAL)
        return GetGroupReviewers(ip=ip, group_id=db_post.group_id, permission=cls._GROUP_PERMISSION_REVIEW)

    @classmethod
    def submit(
        cls, ip: str, user_id: UUID, post_id: UUID,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> str:
        """A szerző beküldi a vázlatát jóváhagyásra; a bírálók push + inbox értesítést kapnak."""
        db_post = cls._load_post(ip=ip, post_id=post_id, scope=scope, requester_group_id=requester_group_id)
        if db_post.author_id != user_id:
            raise PermissionDeniedError(ip=ip, message="Csak a saját bejegyzésedet küldheted be jóváhagyásra.", extra={})
        SubmitReview(ip=ip, post_id=post_id, requested_by=user_id)
        receivers = [r for r in cls._reviewers(ip, db_post) if r != user_id]
        if receivers:
            from conf.notifiers.structures.post.post_review_requested import PostReviewRequested
            cls._notify(
                ip=ip, db_post=db_post, actor_id=user_id,
                notifier=PostReviewRequested(
                    receiver_user_id=receivers, post_title=db_post.title,
                    author_name=GetUserFullName(ip=ip, user_id=user_id)))
        return PostStatus.PENDING_REVIEW.value

    @classmethod
    def withdraw(
        cls, ip: str, user_id: UUID, post_id: UUID,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> str:
        db_post = cls._load_post(ip=ip, post_id=post_id, scope=scope, requester_group_id=requester_group_id)
        if db_post.author_id != user_id:
            raise PermissionDeniedError(ip=ip, message="Csak a saját kérelmedet vonhatod vissza.", extra={})
        WithdrawReview(ip=ip, post_id=post_id, user_id=user_id)
        return PostStatus.DRAFT.value

    @classmethod
    def decide(
        cls, ip: str, user_id: UUID, post_id: UUID, approve: bool, comment: str | None,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> str:
        """Jóváhagyás (→ published, értesítés a megjelenésről) vagy elutasítás (→ draft, indoklással)."""
        db_post = cls._load_post(ip=ip, post_id=post_id, scope=scope, requester_group_id=requester_group_id)
        new_status = DecideReview(
            ip=ip, post_id=post_id, reviewer_id=user_id, approve=approve, comment=comment)
        from conf.notifiers.structures.post.post_review_decided import PostReviewDecided
        if db_post.author_id is not None:  # pyright: ignore[reportUnnecessaryComparison]
            cls._notify(
                ip=ip, db_post=db_post, actor_id=user_id,
                notifier=PostReviewDecided(
                    receiver_user_id=db_post.author_id, post_title=db_post.title, approved=approve))
        if approve:
            PostServices.notify_published(ip=ip, db_post=db_post)
        return new_status

    @classmethod
    def list_pending(
        cls, ip: str, page_number: int, limit: int,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> dict[str, object]:
        if scope == "group" and not isinstance(requester_group_id, UUID):
            raise MissingPrerequisites(ip=ip, message="A csoportos listához a requester_group_id kötelező.", extra={})
        total, items = ListPendingReviews(
            ip=ip, group_id=requester_group_id if scope == "group" else None, page_number=page_number, limit=limit)
        user_cover = UserID()
        return {
            "pending": [
                {
                    "post_id": PostServices.encode_post_id(item.post_id),
                    "title": item.title,
                    "content": item.content,
                    "author": None if item.author_id is None else {
                        "id": user_cover.encode(item.author_id), "name": GetUserFullName(ip=ip, user_id=item.author_id)},
                    "submitted_at": item.submitted_at,
                }
                for item in items
            ],
            "total_pending": total,
            "current_page": page_number,
        }

    @classmethod
    def get_setting(cls, ip: str, group_id: UUID) -> dict[str, bool]:
        return {"require_post_review": GroupReviewSetting.get(ip=ip, group_id=group_id)}

    @classmethod
    def set_setting(cls, ip: str, group_id: UUID, required: bool) -> dict[str, bool]:
        return {"require_post_review": GroupReviewSetting.set(ip=ip, group_id=group_id, required=required)}
