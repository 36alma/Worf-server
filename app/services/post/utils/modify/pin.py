import datetime
from uuid import UUID
from sqlalchemy import and_, func
from sqlalchemy.exc import SQLAlchemyError
from db.session import SessionLocal
from models import post_model
from models.post.post_status import PostStatus
from core import DatabaseError, RecordNotFoundError, ValidationError, logger, config

MAX_PINNED_PER_SCOPE = 3


class PinPost():
    """
    Bejegyzés kitűzése vagy levétele.

    Scope-onként (globális, illetve csoportonként) legfeljebb `MAX_PINNED_PER_SCOPE`
    bejegyzés lehet kitűzve, és csak `published` állapotú bejegyzés tűzhető ki.
    A hívás `__new__`-ban dolgozik: a kitűzés után érvényes `is_pinned` értéket adja vissza.
    """

    def __new__(cls, ip: str, post_id: UUID, pinned: bool) -> bool:  # type: ignore[misc]
        """
        Raises:
            RecordNotFoundError: Ha a bejegyzés nem létezik.
            ValidationError: Ha a bejegyzés nem publikált, vagy elérte a scope a kitűzési limitet.
            DatabaseError: Adatbázishiba esetén.
        """
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = Session.query(post_model.Post).filter(
                        post_model.Post.id == post_id,
                        post_model.Post.deleted_at.is_(None)).with_for_update().first()
                    if db_post is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Bejegyzés nem található.", extra={"post_id": str(post_id)})
                    if db_post.is_pinned == pinned:
                        return pinned
                    if pinned:
                        if db_post.status != PostStatus.PUBLISHED.value:
                            raise ValidationError(
                                ip=ip, message="Csak publikált bejegyzés tűzhető ki.", extra={})
                        scope_filter = (
                            post_model.Post.is_global.is_(True) if db_post.is_global
                            else post_model.Post.group_id == db_post.group_id)
                        count = Session.query(func.count(post_model.Post.id)).filter(
                            and_(scope_filter, post_model.Post.is_pinned.is_(True),
                                 post_model.Post.deleted_at.is_(None))).scalar() or 0
                        if count >= MAX_PINNED_PER_SCOPE:
                            raise ValidationError(
                                ip=ip,
                                message=f"Legfeljebb {MAX_PINNED_PER_SCOPE} bejegyzés tűzhető ki egyszerre.",
                                extra={})
                        db_post.is_pinned = True
                        db_post.pinned_at = datetime.datetime.now(config.Timezone_OBJ)
                    else:
                        db_post.is_pinned = False
                        db_post.pinned_at = None
                    logger.info(ip, {"pinned": pinned, "post_id": str(post_id)}, "Bejegyzés kitűzése módosítva.")
                    return pinned
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a kitűzéskor.",
                extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
