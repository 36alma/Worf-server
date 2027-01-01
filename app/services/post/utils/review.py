from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import (
    DatabaseError, PermissionDeniedError, RecordNotFoundError, ValidationError, config, logger,
)
from db.session import SessionLocal
from models import post_model
from models.group.groups_model import Groups
from models.post.post_review import PostReview
from models.post.post_status import PostStatus

MAX_COMMENT_LENGTH = 1000


@dataclass(frozen=True)
class PendingItem:
    post_id: UUID
    title: str
    content: str
    author_id: UUID | None
    submitted_at: datetime.datetime
    review_id: UUID


@dataclass(frozen=True)
class ReviewInfo:
    decision: str
    comment: str | None
    reviewer_id: UUID | None
    created_at: datetime.datetime
    decided_at: datetime.datetime | None


def _locked_post(Session: OrmSession, ip: str, post_id: UUID, expected_status: str) -> post_model.Post:
    post = Session.query(post_model.Post).filter(
        post_model.Post.id == post_id, post_model.Post.deleted_at.is_(None)).with_for_update().first()
    if post is None:
        raise RecordNotFoundError(ip=ip, message="Bejegyzés nem található.", extra={"post_id": str(post_id)})
    if post.status != expected_status:
        raise ValidationError(
            ip=ip, message=f"A művelet csak {expected_status} állapotú bejegyzésen végezhető.",
            extra={"expected_status": expected_status, "post_id": str(post_id)})
    return post


def _pending_review(Session: OrmSession, ip: str, post_id: UUID) -> PostReview:
    review = Session.scalar(select(PostReview).where(PostReview.post_id == post_id, PostReview.decision == "pending"))
    if review is None:
        raise RecordNotFoundError(ip=ip, message="Nincs függő jóváhagyási kérelem.", extra={"post_id": str(post_id)})
    return review


class SubmitReview():
    """Vázlat beküldése jóváhagyásra: `draft` → `pending_review` + új `pending` kérelem. Visszaadja a kérelem azonosítóját."""
    def __new__(cls, ip: str, post_id: UUID, requested_by: UUID) -> UUID:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    post = _locked_post(Session, ip, post_id, PostStatus.DRAFT.value)
                    post.status = PostStatus.PENDING_REVIEW.value
                    review = PostReview(post_id=post_id, requested_by=requested_by, decision="pending")
                    Session.add(review)
                    Session.flush()
                    logger.info(ip, {"requested_by": str(requested_by), "post_id": str(post_id)}, "Bejegyzés beküldve jóváhagyásra.")
                    return review.id
        except IntegrityError:
            raise ValidationError(ip=ip, message="Ehhez a bejegyzéshez már van függő jóváhagyási kérelem.", extra={})
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a beküldéskor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class WithdrawReview():
    """A szerző visszavonja a kérelmet: `pending_review` → `draft`."""
    def __new__(cls, ip: str, post_id: UUID, user_id: UUID) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    post = _locked_post(Session, ip, post_id, PostStatus.PENDING_REVIEW.value)
                    review = _pending_review(Session, ip, post_id)
                    review.decision = "withdrawn"
                    review.decided_at = datetime.datetime.now(config.Timezone_OBJ)
                    post.status = PostStatus.DRAFT.value
                    logger.info(ip, {"user_id": str(user_id), "post_id": str(post_id)}, "Jóváhagyási kérelem visszavonva.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a visszavonáskor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class DecideReview():
    """
    Döntés a függő kérelemről. Jóváhagyás: `pending_review` → `published`; elutasítás (indoklással):
    → `draft`. A szerző a saját bejegyzését nem bírálhatja. A döntés és az állapotváltás egy tranzakció.
    Visszaadja az új állapotot.
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, post_id: UUID, reviewer_id: UUID, approve: bool, comment: str | None,
    ) -> str:
        comment = comment.strip() if comment else None
        if not approve and not comment:
            raise ValidationError(ip=ip, message="Elutasításhoz indoklás szükséges.", extra={})
        if comment and len(comment) > MAX_COMMENT_LENGTH:
            raise ValidationError(ip=ip, message=f"Az indoklás legfeljebb {MAX_COMMENT_LENGTH} karakter lehet.", extra={})
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    post = _locked_post(Session, ip, post_id, PostStatus.PENDING_REVIEW.value)
                    if post.author_id == reviewer_id:
                        raise PermissionDeniedError(ip=ip, message="A saját bejegyzésedet nem hagyhatod jóvá vagy utasíthatod el.", extra={})
                    review = _pending_review(Session, ip, post_id)
                    now = datetime.datetime.now(config.Timezone_OBJ)
                    review.decision = "approved" if approve else "rejected"
                    review.reviewer_id = reviewer_id
                    review.comment = comment
                    review.decided_at = now
                    post.status = PostStatus.PUBLISHED.value if approve else PostStatus.DRAFT.value
                    post.updated_at = now
                    logger.info(ip, {"decision": review.decision, "reviewer_id": str(reviewer_id), "post_id": str(post_id)}, "Jóváhagyási döntés rögzítve.")
                    return post.status
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a döntéskor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class ListPendingReviews():
    """Függő kérelmek lapozva (régebbi elöl). `group_id=None`: globális bejegyzések."""
    def __new__(  # type: ignore[misc]
        cls, ip: str, group_id: UUID | None, page_number: int, limit: int,
    ) -> tuple[int, list[PendingItem]]:
        scope = post_model.Post.is_global.is_(True) if group_id is None else (
            (post_model.Post.is_global.is_(False)) & (post_model.Post.group_id == group_id))
        base = (
            select(PostReview, post_model.Post)
            .join(post_model.Post, post_model.Post.id == PostReview.post_id)
            .where(PostReview.decision == "pending", post_model.Post.deleted_at.is_(None),
                   post_model.Post.status == PostStatus.PENDING_REVIEW.value, scope))
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    total = Session.scalar(select(func.count()).select_from(base.subquery())) or 0
                    rows = Session.execute(
                        base.order_by(PostReview.created_at, PostReview.id)
                        .limit(limit).offset((page_number - 1) * limit)).all()
                    return total, [
                        PendingItem(p.id, p.title, p.content, p.author_id, r.created_at, r.id) for r, p in rows]
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a függő kérelmek lekérdezésekor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})


class GetLatestReview():
    """A bejegyzés legutóbbi jóváhagyási kérelme (a szerzőnek: döntés, indoklás)."""
    def __new__(cls, ip: str, post_id: UUID) -> ReviewInfo | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    r = Session.scalar(
                        select(PostReview).where(PostReview.post_id == post_id)
                        .order_by(PostReview.created_at.desc(), PostReview.id.desc()).limit(1))
                    return None if r is None else ReviewInfo(r.decision, r.comment, r.reviewer_id, r.created_at, r.decided_at)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a kérelem lekérdezésekor.", extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})


class GroupReviewSetting():
    """A csoport „kötelező jóváhagyás” beállítása: `get` (alapérték False) és `set`."""
    @staticmethod
    def get(ip: str, group_id: UUID) -> bool:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    value = Session.scalar(select(Groups.require_post_review).where(Groups.id == group_id))
                    return bool(value)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a beállítás lekérdezésekor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})

    @staticmethod
    def set(ip: str, group_id: UUID, required: bool) -> bool:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    group = Session.get(Groups, group_id)
                    if group is None:
                        raise RecordNotFoundError(ip=ip, message="A csoport nem található.", extra={"group_id": str(group_id)})
                    group.require_post_review = required
                    audit.record(Session, AuditAction.GROUP_REVIEW_SETTINGS_CHANGED, target_type="group",
                                 target_id=group_id, group_id=group_id)
                    logger.info(ip, {"required": required, "group_id": str(group_id)}, "Kötelező bejegyzés-jóváhagyás beállítva.")
                    return required
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a beállítás mentésekor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})


def GetGroupReviewers(ip: str, group_id: UUID, permission: str) -> list[UUID]:
    """A csoport aktív tagjai, akiknek a szerepköre tartalmazza a bírálói jogosultságot."""
    # Késői import: a services.minutes csomag betöltése körkörös importot okozna.
    from services.minutes.utils.eligibility import _membership_permission_query  # pyright: ignore[reportPrivateUsage]
    try:
        with SessionLocal() as Session:
            return [row[0] for row in _membership_permission_query(Session, group_id, (permission,)).all()]
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a bírálók lekérdezésekor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
