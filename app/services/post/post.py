from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID
import math

from fastapi import HTTPException
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.exc import SQLAlchemyError

from core import (
    DatabaseError,
    MissingPrerequisites,
    PermissionDeniedError,
    RecordNotFoundError,
    ValidationError,
    config,
    logger,
)
from db.session import SessionLocal
from models import (
    group_permissions_model,
    group_members_models,
    group_role_permission_model,
    group_roles_model,
    permission_model,
    post_model,
    role_model,
    role_permission_model,
    user_model,
)
from services.group.utils.get.group_id import GroupID
from services.post.utils.create.category import CreatePostCategory
from services.post.utils.delete.category import DeletePostCategory
from services.group.utils.get.member.group_member_all_group_from_user_id import (
    GetGroupMemberAllGroupFromUserID,
)
from models.post.post_status import PostStatus
from schemas.JSON.post.postdb_schema import PostDBSCHEMA
from services.post.utils.create.post import CreatePost
from services.post.utils.get.tag_id_cover import PostTagIDCover
from services.post.utils.link import GetPostLinks, ResolvePostLinks, SetPostLinks, decode_entity_id, encode_entity_id
from services.post.utils.review import GetLatestReview, GroupReviewSetting
from services.post.utils.read import GetPostReaders, GetReadPostIds, MarkPostsRead
from services.post.utils.tag import (
    CreatePostTag,
    DeletePostTag,
    GetPostTags,
    GetTagsOfPost,
    ResolvePostTags,
    SetPostTags,
)
from models.post.post_read import PostRead
from models.post.post_tag import PostTagLink
from services.post.utils.delete.restore import RestorePost
from services.post.utils.delete.purge import PurgePost
from services.post.utils.delete.post import DeletePost
from services.post.utils.get.all import GetAllParameter
from services.post.utils.get.category.all_parameter import GetPostCategory
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.post.utils.get.post_id_cover import PostIDCover
from services.post.utils.modify.category import ModifyPostCategory
from services.post.utils.modify.archive_expired import ArchiveExpiredPosts
from services.post.utils.modify.pin import PinPost
from services.post.utils.modify.publish_due import PublishDuePosts
from services.post.utils.modify.post import ModifyPost
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from conf.notifiers.structures.post.post_created import PostCreated as PostCreatedNotifier
from services.group.utils.get.member.group_member_all_from_group_id import GetGroupMemberAllFromGroupID
from services.group.utils.get.group_name import GetGroupName
from services.notifiers import Notifiers
import asyncio


_AUTHOR_ONLY_STATUSES = (
    PostStatus.DRAFT.value, PostStatus.PENDING_REVIEW.value, PostStatus.SCHEDULED.value)


class PostServices:
    _PERMISSION_DELETE_OTHER_GLOBAL = "post.delete.other.global"
    _PERMISSION_MODIFY_OTHER_GLOBAL = "post.modify.other.global"
    _GROUP_PERMISSION_DELETE_OTHER = "group.post.delete.other"
    _GROUP_PERMISSION_MODIFY_OTHER = "group.post.modify.other"

    @classmethod
    def encode_post_id(cls, post_id: UUID) -> str:
        return PostIDCover().encode(post_id)

    @classmethod
    def decode_post_id(cls, ip: str, post_id_encrypted: str) -> UUID:
        return PostIDCover().decode(ip=ip, post_id_encrypted=post_id_encrypted)

    @staticmethod
    def _decode_post_category_id(ip: str, post_category_id: str) -> UUID:
        if not post_category_id.strip():
            raise ValidationError(
                ip=ip,
                message="A post_category_id mező kötelező.",
                extra={},
            )
        return PostCategoryIDCover().decode(post_category_id)

    @classmethod
    def create_post_category(
        cls,
        ip: str,
        name: str,
        description: str,
        created_by: UUID | None = None,
    ) -> str:
        db_post_category_id = CreatePostCategory(
            ip=ip,
            name=name,
            description=description,
            created_by=created_by,
        )
        return PostCategoryIDCover().encode(db_post_category_id)

    @classmethod
    def modify_post_category(
        cls,
        ip: str,
        post_category_id: str,
        name: str | None = None,
        description: str | None = None,
        created_by: UUID | None = None,
    ) -> list[str]:
        return ModifyPostCategory(
            ip=ip,
            post_category_id=cls._decode_post_category_id(
                ip=ip,
                post_category_id=post_category_id,
            ),
            name=name,
            description=description,
            created_by=created_by,
        )

    @classmethod
    def delete_post_category(cls, ip: str, post_category_id: str) -> bool | None:
        return DeletePostCategory(
            ip=ip,
            post_category_id=cls._decode_post_category_id(
                ip=ip,
                post_category_id=post_category_id,
            ),
        )

    @classmethod
    def get_post_category(
        cls,
        ip: str,
        post_category_id: str | None = None,
        name: str | None = None,
        description: str | None = None,
        created_by: UUID | None = None,
        limit: int | None = None,
    ) -> list[dict[str, str | None | datetime]]:
        effective_limit = min(limit or 50, 200)  # SECURITY FIX: VULN-010
        decoded_post_category_id = None
        if isinstance(post_category_id, str) and post_category_id.strip():
            decoded_post_category_id = cls._decode_post_category_id(
                ip=ip,
                post_category_id=post_category_id,
            )

        db_categories = GetPostCategory(
            ip=ip,
            post_category_id=decoded_post_category_id,
            name=name,
            description=description,
            created_by=created_by,
            limit=effective_limit,
        )

        id_cover = PostCategoryIDCover()
        user_cover = UserID()
        result: list[dict[str, str | None | datetime]] = []
        for db_category in db_categories:
            result.append(
                {
                    "post_category_id": id_cover.encode(db_category.id),
                    "post_category_uuid": str(db_category.id),
                    "name": db_category.name,
                    "description": db_category.description,
                    "created_by": user_cover.encode(db_category.created_by)
                    if isinstance(db_category.created_by, UUID)
                    else None,
                    "created_at": db_category.created_at,
                    "updated_at": db_category.updated_at,
                }
            )

        return result

    @classmethod
    def _get_user_role_name(cls, ip: str, user_id: UUID) -> str | None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_role_name = (
                        Session.query(role_model.Role.name)
                        .join(user_model.User, user_model.User.role_id == role_model.Role.id)
                        .filter(user_model.User.id == user_id)
                        .scalar()
                    )
                    if isinstance(db_role_name, str) and db_role_name.strip():
                        return db_role_name.strip().lower()
                    return None
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a felhasználó szerepkörének lekérdezése közben.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )

    @classmethod
    def _has_global_permission(
        cls,
        *,
        ip: str,
        user_id: UUID,
        permission_name: str,
    ) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user_permission = (
                        Session.query(permission_model.Permission.id)
                        .join(
                            role_permission_model.RolePermission,
                            role_permission_model.RolePermission.permission_id
                            == permission_model.Permission.id,
                        )
                        .join(
                            role_model.Role,
                            role_model.Role.id == role_permission_model.RolePermission.role_id,
                        )
                        .join(user_model.User, user_model.User.role_id == role_model.Role.id)
                        .filter(
                            user_model.User.id == user_id,
                            permission_model.Permission.name == permission_name,
                        )
                        .first()
                    )
                    return db_user_permission is not None
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a globális jogosultság ellenőrzésekor.",
                    extra={"permission": permission_name, "error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )

    @classmethod
    def _has_group_permission(
        cls,
        *,
        ip: str,
        user_id: UUID,
        group_id: UUID,
        group_permission_name: str,
    ) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers.group_role_id)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise PermissionDeniedError(
                            ip=ip,
                            message="Nincs jogosultsága ehhez a művelethez.",
                            extra={},
                        )  # SECURITY FIX: VULN-003
                    group_role_id = db_member.group_role_id
                    if group_role_id is None:
                        return False  # SECURITY FIX: VULN-003

                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions.id)
                        .join(
                            group_role_permission_model.GroupRolePermission,
                            group_role_permission_model.GroupRolePermission.group_permission_id
                            == group_permissions_model.GroupPermissions.id,
                        )
                        .join(
                            group_roles_model.GroupRoles,
                            group_roles_model.GroupRoles.id
                            == group_role_permission_model.GroupRolePermission.group_role_id,
                        )
                        .filter(
                            group_roles_model.GroupRoles.group_id == group_id,
                            group_roles_model.GroupRoles.id == group_role_id,  # SECURITY FIX: VULN-003
                            group_permissions_model.GroupPermissions.name
                            == group_permission_name,
                        )
                        .first()
                    )
                    return db_group_permission is not None
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a csoportjogosultság ellenőrzésekor.",
                    extra={"permission": group_permission_name, "error_type": type(exc).__name__, "user_id": str(user_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @classmethod
    def _enforce_review_policy(
        cls, *, ip: str, user_id: UUID, is_global: bool, group_id: UUID | None,
        current_status: str | None, new_status: str | None, text_change: bool = False,
    ) -> None:
        """
        A jóváhagyási folyamat szabályai a közvetlen létrehozás/módosítás útján:
        - `pending_review`-ba csak a `/post/review/submit` visz, onnan csak a döntés/visszavonás vezet ki;
        - beküldött bejegyzés címe/tartalma nem szerkeszthető (nehogy jóváhagyás után más szöveg jelenjen meg);
        - kötelező jóváhagyású csoportban közvetlenül publikálni/időzíteni csak a bírálói joggal lehet.
        """
        if new_status == PostStatus.PENDING_REVIEW.value:
            raise ValidationError(ip=ip, message="Jóváhagyásra a /post/review/submit végponttal küldhető be a bejegyzés.", extra={})
        if current_status == PostStatus.PENDING_REVIEW.value and (new_status is not None or text_change):
            raise ValidationError(
                ip=ip, message="Beküldött bejegyzés nem módosítható: vond vissza a kérelmet, vagy várd meg a döntést.", extra={})
        if (
            new_status in (PostStatus.PUBLISHED.value, PostStatus.SCHEDULED.value)
            and new_status != current_status and not is_global and isinstance(group_id, UUID)
            and GroupReviewSetting.get(ip=ip, group_id=group_id)
            and not cls._has_group_permission(
                ip=ip, user_id=user_id, group_id=group_id, group_permission_name="group.post.review")
        ):
            raise PermissionDeniedError(
                ip=ip, message="Ebben a csoportban a bejegyzéseket jóváhagyásra kell beküldeni (/post/review/submit).", extra={})

    @classmethod
    def notify_published(cls, ip: str, db_post: PostDBSCHEMA) -> None:
        """Értesítés egy most publikálttá vált bejegyzésről (pl. jóváhagyás után)."""
        if isinstance(db_post.category_id, UUID):
            cls.__send_post_created_notification(
                ip=ip, user_id=db_post.author_id, title=db_post.title, is_global=db_post.is_global,
                group_id=db_post.group_id, category_id=db_post.category_id, post_id=db_post.id)

    @classmethod
    def _review_info(cls, ip: str, db_post: PostDBSCHEMA, user_id: UUID, post_id: UUID) -> dict[str, str | None] | None:
        """A szerzőnek: a legutóbbi jóváhagyási kérelem döntése és indoklása (vázlat / beküldött állapotban)."""
        if db_post.author_id != user_id or db_post.status not in (
                PostStatus.DRAFT.value, PostStatus.PENDING_REVIEW.value):
            return None
        info = GetLatestReview(ip=ip, post_id=post_id)
        if info is None:
            return None
        return {
            "decision": info.decision,
            "comment": info.comment,
            "decided_at": info.decided_at.isoformat() if info.decided_at else None,
        }

    @staticmethod
    def _validate_schedule(
        *, ip: str, status: str, publish_at: datetime | None, current_publish_at: datetime | None = None,
    ) -> None:
        """`scheduled`-hez kötelező a jövőbeli `publish_at`; más állapothoz nem adható meg."""
        if status != PostStatus.SCHEDULED.value:
            if publish_at is not None:
                raise ValidationError(
                    ip=ip, message="A publish_at csak scheduled állapotú bejegyzéshez adható meg.", extra={})
            return
        effective = publish_at or current_publish_at
        if effective is None:
            raise ValidationError(ip=ip, message="Időzített bejegyzéshez a publish_at megadása kötelező.", extra={})
        if effective.tzinfo is None:
            raise ValidationError(ip=ip, message="A publish_at időzónával megadott időpont kell legyen.", extra={})
        if publish_at is not None and publish_at <= datetime.now(publish_at.tzinfo):
            raise ValidationError(ip=ip, message="A publish_at jövőbeli időpont kell legyen.", extra={})

    @staticmethod
    def _validate_expiry(
        *, ip: str, expires_at: datetime | None, status: str, publish_at: datetime | None,
        current_expires_at: datetime | None = None, clear_expires_at: bool = False,
    ) -> None:
        """A lejárat időzónás, jövőbeli és az időzített publikálás után van; publikálni nem lehet lejárt bejegyzést."""
        if expires_at is not None:
            if expires_at.tzinfo is None:
                raise ValidationError(ip=ip, message="Az expires_at időzónával megadott időpont kell legyen.", extra={})
            if expires_at <= datetime.now(expires_at.tzinfo):
                raise ValidationError(ip=ip, message="Az expires_at jövőbeli időpont kell legyen.", extra={})
            if publish_at is not None and expires_at <= publish_at:
                raise ValidationError(ip=ip, message="Az expires_at a publish_at után kell legyen.", extra={})
            return
        if (
            status == PostStatus.PUBLISHED.value and not clear_expires_at
            and current_expires_at is not None and current_expires_at <= datetime.now(current_expires_at.tzinfo)
        ):
            raise ValidationError(
                ip=ip, message="A lejárt bejegyzés csak új expires_at megadásával vagy a lejárat törlésével publikálható.", extra={})

    @classmethod
    def archive_expired_posts(cls) -> int:
        """Ütemező hívja: a lejárt publikált bejegyzések archiválása."""
        archived = ArchiveExpiredPosts()
        if archived:
            logger.info(False, {"count": archived}, "Lejárt bejegyzések archiválva.")
        return archived

    @classmethod
    def publish_due_posts(cls) -> int:
        """Ütemező hívja: a lejárt időzítésű bejegyzések publikálása és az értesítések kiküldése."""
        due = PublishDuePosts()
        for post in due:
            logger.info(False, {"post_id": str(post.id)}, "Időzített bejegyzés publikálva.")
            if isinstance(post.category_id, UUID):
                cls.__send_post_created_notification(
                    ip="scheduler",
                    user_id=post.author_id,
                    title=post.title,
                    is_global=post.is_global,
                    group_id=post.group_id,
                    category_id=post.category_id,
                    post_id=post.id,
                )
        return len(due)

    @classmethod
    def create_post_tag(cls, ip: str, name: str, group_id: UUID | None, created_by: UUID | None) -> str:
        return PostTagIDCover().encode(
            CreatePostTag(ip=ip, name=name, group_id=group_id, created_by=created_by))

    @classmethod
    def delete_post_tag(cls, ip: str, tag_id: str, group_id: UUID | None) -> bool:
        return DeletePostTag(
            ip=ip, tag_id=PostTagIDCover().decode(ip=ip, tag_id_encrypted=tag_id), group_id=group_id)

    @classmethod
    def get_post_tags(cls, ip: str, group_id: UUID | None) -> list[dict[str, str]]:
        cover = PostTagIDCover()
        return [{"tag_id": cover.encode(tag.id), "name": tag.name} for tag in GetPostTags(ip=ip, group_id=group_id)]

    @classmethod
    def decode_links(cls, ip: str, links: list[tuple[str, str]]) -> list[tuple[str, UUID]]:
        return [(entity_type, decode_entity_id(ip, entity_type, raw_id)) for entity_type, raw_id in links]

    @classmethod
    def decode_tag_ids(cls, ip: str, tag_ids: list[str]) -> list[UUID]:
        cover = PostTagIDCover()
        return [cover.decode(ip=ip, tag_id_encrypted=tag_id) for tag_id in tag_ids]

    @staticmethod
    def _validate_status(*, ip: str, status: str) -> str:
        if status not in {s.value for s in PostStatus}:
            raise ValidationError(
                ip=ip,
                message=f"Érvénytelen bejegyzés állapot: {status}. Megengedett: draft, pending_review, scheduled, published, archived.",
                extra={},
            )
        return status

    @classmethod
    def create_post(
        cls,
        ip: str,
        user_id: UUID,
        title: str,
        content: str,
        is_global: bool,
        group_id: str | None,
        category_id: UUID,
        status: str = PostStatus.PUBLISHED.value,
        tag_ids: list[UUID] | None = None,
        publish_at: datetime | None = None,
        expires_at: datetime | None = None,
        comments_enabled: bool = True,
        links: list[tuple[str, UUID]] | None = None,
    ) -> None | str:
        status = cls._validate_status(ip=ip, status=status)
        cls._validate_schedule(ip=ip, status=status, publish_at=publish_at)
        cls._validate_expiry(ip=ip, expires_at=expires_at, status=status, publish_at=publish_at)
        _group_id = None
        if is_global is False and isinstance(group_id, str):
            _group_id = GroupID().decode(group_id)
        elif is_global is True and isinstance(group_id, str):
            raise ValidationError(
                ip=ip,
                message="A globális bejegyzésnek nem lehet csoporthoz kötni.",
                extra={},
            )

        elif is_global is False and group_id is None:
            raise MissingPrerequisites(
                ip=ip,
                message=(
                    "Ha nem globális bejegyzést hoz létre, akkor a csoport "
                    "azonosítója nem lehet None."
                ),
                extra={},
            )

        cls._enforce_review_policy(
            ip=ip, user_id=user_id, is_global=is_global, group_id=_group_id,
            current_status=None, new_status=status)
        resolved_tag_ids = ResolvePostTags(
            ip=ip, tag_ids=tag_ids or [], is_global=is_global, group_id=_group_id)
        resolved_links = ResolvePostLinks(ip=ip, links=links or [], is_global=is_global, group_id=_group_id)

        db_post_id = CreatePost(
            ip=ip,
            title=title,
            content=content,
            is_global=is_global,
            group_id=_group_id,
            category_id=category_id,
            author_id=user_id,
            status=status,
            publish_at=publish_at,
            expires_at=expires_at,
            comments_enabled=comments_enabled,
        )
        if resolved_tag_ids:
            SetPostTags(ip=ip, post_id=db_post_id, tag_ids=resolved_tag_ids)
        if resolved_links:
            SetPostLinks(ip=ip, post_id=db_post_id, links=resolved_links, created_by=user_id)
        if status == PostStatus.PUBLISHED.value:
            cls.__send_post_created_notification(
                ip=ip,
                user_id=user_id,
                title=title,
                is_global=is_global,
                group_id=_group_id,
                category_id=category_id,
                post_id=db_post_id,
            )
        return cls.encode_post_id(db_post_id)

    @staticmethod
    def __send_post_created_notification(
        ip: str, user_id: UUID, title: str, is_global: bool,
        group_id: UUID | None, category_id: UUID, post_id: UUID | None = None,
    ) -> None:
        try:
            from services.post.utils.get.category.all_parameter import GetPostCategory
            from conf.notifiers.structures.post.global_post_created import GlobalPostCreated as GlobalPostCreatedNotifier
            from services.permissions.utils.get_users_with_permission import GetUsersWithPermission
            author_name = GetUserFullName(ip=ip, user_id=user_id)
            category_name = ""
            try:
                categories = GetPostCategory(ip=ip, post_category_id=category_id, limit=1)
                if categories:
                    category_name = categories[0].name if hasattr(categories[0], 'name') else str(categories[0])
            except Exception:
                pass
            receiver_ids: list[UUID] = []
            group_name: str | None = None
            if is_global:
                receiver_ids = GetUsersWithPermission(ip=ip, permission_name="post.get.global")
            elif isinstance(group_id, UUID):
                group_name_obj = GetGroupName(ip=ip, group_id=group_id)
                group_name = group_name_obj if isinstance(group_name_obj, str) else None
                receiver_ids = GetGroupMemberAllFromGroupID(ip=ip, group_id=group_id)
            if not receiver_ids:
                return
            if is_global:
                notifier = GlobalPostCreatedNotifier(
                    receiver_user_id=receiver_ids,
                    post_title=title,
                    category_name=category_name,
                    author_name=author_name if isinstance(author_name, str) else "",
                )
            else:
                notifier = PostCreatedNotifier(
                    receiver_user_id=receiver_ids,
                    post_title=title,
                    category_name=category_name,
                    author_name=author_name if isinstance(author_name, str) else "",
                    group_name=group_name,
                )
            notifier.with_context(
                group_id=None if is_global else group_id, entity_type="post", entity_id=post_id, actor_user_id=user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            from core import logger
            logger.error(ip, {"error_type": type(e).__name__, "user_id": str(user_id), "error_message": str(e)}, "Bejegyzés létrehozási értesítés küldése sikertelen.")

    @classmethod
    def _validate_modify_scope(
        cls,
        *,
        ip: str,
        db_post: post_model.Post,
        scope: Literal["global", "group"],
        is_global: bool | None,
        group_id: UUID | None,
        requester_group_id: UUID | None,
        post_id: UUID,
    ) -> None:
        if scope == "global":
            if db_post.is_global is not True:
                raise ValidationError(
                    ip=ip,
                    message="A módosítandó bejegyzés nem globális.",
                    extra={"post_id": str(post_id)},
                )
            if is_global is False:
                raise ValidationError(
                    ip=ip,
                    message=(
                        "Globális bejegyzés global végponton nem állítható át "
                        "csoportos bejegyzéssé."
                    ),
                    extra={},
                )
            if isinstance(group_id, UUID):
                raise ValidationError(
                    ip=ip,
                    message="Globális bejegyzéshez nem adható group_id.",
                    extra={},
                )
        else:
            if db_post.is_global is not False:
                raise ValidationError(
                    ip=ip,
                    message="A módosítandó bejegyzés nem csoportos.",
                    extra={"post_id": str(post_id)},
                )
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés módosításához a requester_group_id kötelező.",
                    extra={},
                )
            if db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message="A bejegyzés nem a kérésben megadott csoporthoz tartozik.",
                    extra={"post_id": str(post_id), "requester_group_id": str(requester_group_id)},
                )
            if is_global is True:
                raise ValidationError(
                    ip=ip,
                    message="Csoportos bejegyzés group végponton nem állítható globálisra.",
                    extra={},
                )
            if isinstance(group_id, UUID) and group_id != requester_group_id:
                raise ValidationError(
                    ip=ip,
                    message="A bejegyzés group_id mezője nem módosítható másik csoportra.",
                    extra={},
                )

    @classmethod
    def _check_modify_permission(
        cls,
        *,
        ip: str,
        user_id: UUID,
        db_post: post_model.Post,
        scope: Literal["global", "group"],
        post_id: UUID,
    ) -> None:
        if db_post.author_id == user_id:
            return

        if scope == "global":
            can_modify_other = cls._has_global_permission(
                ip=ip,
                user_id=user_id,
                permission_name=cls._PERMISSION_MODIFY_OTHER_GLOBAL,
            )
        else:
            if not isinstance(db_post.group_id, UUID):
                raise ValidationError(
                    ip=ip,
                    message=(
                        "A bejegyzés hibás állapotban van: csoportosként jelölt, "
                        "de nincs group_id."
                    ),
                    extra={},
                )
            can_modify_other = cls._has_group_permission(
                ip=ip,
                user_id=user_id,
                group_id=db_post.group_id,
                group_permission_name=cls._GROUP_PERMISSION_MODIFY_OTHER,
            )

        if can_modify_other is not True:
            raise PermissionDeniedError(
                ip=ip,
                message="Nincs jogosultságod más felhasználó bejegyzésének módosítására.",
                extra={"post_id": str(post_id)},
            )

    @classmethod
    def _validate_modify_timing(
        cls, *, ip: str, db_post: PostDBSCHEMA, status: str | None, publish_at: datetime | None,
        expires_at: datetime | None, clear_expires_at: bool,
    ) -> None:
        effective_status = status or db_post.status
        if status is not None or publish_at is not None:
            cls._validate_schedule(
                ip=ip, status=effective_status, publish_at=publish_at,
                current_publish_at=db_post.publish_at if status is None else None)
        if expires_at is not None and clear_expires_at:
            raise ValidationError(ip=ip, message="Az expires_at megadása és törlése egyszerre nem kérhető.", extra={})
        cls._validate_expiry(
            ip=ip, expires_at=expires_at, status=effective_status,
            publish_at=publish_at or (db_post.publish_at if effective_status == PostStatus.SCHEDULED.value else None),
            current_expires_at=db_post.expires_at, clear_expires_at=clear_expires_at)

    @classmethod
    def modify_post(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
        scope: Literal["global", "group"] = "global",
        requester_group_id: UUID | None = None,
        title: str | None = None,
        content: str | None = None,
        is_global: bool | None = None,
        group_id: UUID | None = None,
        category_id: UUID | None = None,
        author_id: UUID | None = None,
        status: str | None = None,
        tag_ids: list[UUID] | None = None,
        publish_at: datetime | None = None,
        expires_at: datetime | None = None,
        clear_expires_at: bool = False,
        comments_enabled: bool | None = None,
        links: list[tuple[str, UUID]] | None = None,
    ) -> list[str] | None:
        if status is not None:
            status = cls._validate_status(ip=ip, status=status)
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        cls._validate_modify_timing(
            ip=ip, db_post=db_post, status=status, publish_at=publish_at,
            expires_at=expires_at, clear_expires_at=clear_expires_at)
        cls._enforce_review_policy(
            ip=ip, user_id=user_id, is_global=db_post.is_global, group_id=db_post.group_id,
            current_status=db_post.status, new_status=status,
            text_change=title is not None or content is not None)

        cls._validate_modify_scope(
            ip=ip,
            db_post=db_post,
            scope=scope,
            is_global=is_global,
            group_id=group_id,
            requester_group_id=requester_group_id,
            post_id=post_id,
        )

        cls._check_modify_permission(
            ip=ip,
            user_id=user_id,
            db_post=db_post,
            scope=scope,
            post_id=post_id,
        )

        resolved_tag_ids = (
            ResolvePostTags(ip=ip, tag_ids=tag_ids, is_global=db_post.is_global, group_id=db_post.group_id)
            if tag_ids is not None else None)
        resolved_links = (
            ResolvePostLinks(ip=ip, links=links, is_global=db_post.is_global, group_id=db_post.group_id)
            if links is not None else None)

        changes = ModifyPost(
            ip=ip,
            post_id=post_id,
            title=title,
            content=content,
            is_global=is_global,
            group_id=group_id,
            category_id=category_id,
            author_id=author_id,
            status=status,
            publish_at=publish_at,
            expires_at=expires_at,
            clear_expires_at=clear_expires_at,
            comments_enabled=comments_enabled,
            editor_id=user_id,
        )
        if resolved_tag_ids is not None and SetPostTags(ip=ip, post_id=post_id, tag_ids=resolved_tag_ids):
            changes = (changes or []) + ["A címkék módosítása sikeres."]
        if resolved_links is not None and SetPostLinks(
                ip=ip, post_id=post_id, links=resolved_links, created_by=user_id):
            changes = (changes or []) + ["A kapcsolt entitások módosítása sikeres."]
        # Vázlatból első publikálásnál megy ki az értesítés (létrehozáskor a vázlat nem értesít).
        if (
            changes
            and status == PostStatus.PUBLISHED.value
            and db_post.status in (PostStatus.DRAFT.value, PostStatus.SCHEDULED.value)
            and isinstance(db_post.category_id, UUID)
        ):
            cls.__send_post_created_notification(
                ip=ip,
                user_id=db_post.author_id,
                title=title or db_post.title,
                is_global=db_post.is_global,
                group_id=db_post.group_id,
                category_id=category_id or db_post.category_id,
                post_id=post_id,
            )
        return changes

    @staticmethod
    def _is_in_delete_scope(
        db_post: post_model.Post, scope: Literal["all", "global", "group"], requester_group_ids: list[UUID],
    ) -> bool:
        """Illik-e a hatókör a posztra. Csoportos posztnál a hívónak most is tagnak kell lennie: a szerzőség
        kilépés után nem jogosít."""
        if scope == "global":
            return db_post.is_global is True
        if scope == "group" and db_post.is_global is not False:
            return False
        return db_post.is_global is True or db_post.group_id in requester_group_ids

    @classmethod
    def _check_delete_permissions(
        cls,
        *,
        ip: str,
        user_id: UUID,
        unique_post_ids: list[UUID],
        db_posts_by_id: dict[UUID, post_model.Post],
        scope: Literal["all", "global", "group"],
        can_delete_other_global_posts: bool,
        requester_group_ids: list[UUID],
        group_permission_cache: dict[UUID, bool],
    ) -> None:
        unauthorized_post_ids: list[UUID] = []
        for p_id in unique_post_ids:
            db_post = db_posts_by_id[p_id]

            if not cls._is_in_delete_scope(db_post, scope, requester_group_ids):
                unauthorized_post_ids.append(p_id)
                continue

            if db_post.author_id == user_id:
                continue

            if db_post.is_global is True and can_delete_other_global_posts:
                continue

            if isinstance(db_post.group_id, UUID) and db_post.group_id in requester_group_ids:
                if db_post.group_id not in group_permission_cache:
                    group_permission_cache[db_post.group_id] = cls._has_group_permission(
                        ip=ip,
                        user_id=user_id,
                        group_id=db_post.group_id,
                        group_permission_name=cls._GROUP_PERMISSION_DELETE_OTHER,
                    )
                if group_permission_cache[db_post.group_id]:
                    continue

            unauthorized_post_ids.append(p_id)

        if unauthorized_post_ids:
            raise PermissionDeniedError(
                ip=ip,
                message="Nincs jogosultságod egy vagy több bejegyzés törléséhez.",
                extra={"count": len(unauthorized_post_ids), "unauthorized_post_ids": [str(pid) for pid in unauthorized_post_ids]},
            )

    @classmethod
    def _authorize_posts(
        cls,
        *,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"],
        in_trash: bool,
    ) -> list[UUID]:
        """Betölti és jogosultság szerint ellenőrzi a bejegyzéseket (`in_trash`: a kukában lévőket)."""
        if not post_ids:
            raise ValidationError(ip=ip, message="A bejegyzések listája üres.", extra={})

        # Többször beadott azonosítókat egyszer kezelünk.
        unique_post_ids = list(dict.fromkeys(post_ids))
        can_delete_other_global_posts = cls._has_global_permission(
            ip=ip,
            user_id=user_id,
            permission_name=cls._PERMISSION_DELETE_OTHER_GLOBAL,
        )
        requester_group_ids = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)
        group_permission_cache: dict[UUID, bool] = {}

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    deleted_filter = (
                        post_model.Post.deleted_at.is_not(None) if in_trash
                        else post_model.Post.deleted_at.is_(None))
                    db_posts = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id.in_(unique_post_ids), deleted_filter)
                        .all()
                    )

                    db_posts_by_id = {db_post.id: db_post for db_post in db_posts}
                    missing_post_ids = [
                        p_id for p_id in unique_post_ids if p_id not in db_posts_by_id
                    ]
                    if missing_post_ids:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Egy vagy több bejegyzés nem található.",
                            extra={"count": len(missing_post_ids), "missing_post_ids": [str(pid) for pid in missing_post_ids]},
                        )

                    cls._check_delete_permissions(
                        ip=ip,
                        user_id=user_id,
                        unique_post_ids=unique_post_ids,
                        db_posts_by_id=db_posts_by_id,
                        scope=scope,
                        can_delete_other_global_posts=can_delete_other_global_posts,
                        requester_group_ids=requester_group_ids,
                        group_permission_cache=group_permission_cache,
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a bejegyzések ellenőrzése közben.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                )
        return unique_post_ids

    @classmethod
    def delete_post(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[str, Literal[True] | None]:
        """Kukába helyezi (soft delete) a bejegyzéseket."""
        unique_post_ids = cls._authorize_posts(
            ip=ip, user_id=user_id, post_ids=post_ids, scope=scope, in_trash=False)
        return {
            cls.encode_post_id(p_id): DeletePost(ip=ip, user_id=user_id, post_id=p_id)
            for p_id in unique_post_ids
        }

    @classmethod
    def restore_post(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[str, Literal[True]]:
        """Visszaállítja a kukából a bejegyzéseket (a törléssel azonos jogosultsági szabályok)."""
        unique_post_ids = cls._authorize_posts(
            ip=ip, user_id=user_id, post_ids=post_ids, scope=scope, in_trash=True)
        return {
            cls.encode_post_id(p_id): RestorePost(ip=ip, user_id=user_id, post_id=p_id)
            for p_id in unique_post_ids
        }

    @classmethod
    def purge_post(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[str, Literal[True]]:
        """Véglegesen törli a kukában lévő bejegyzéseket."""
        unique_post_ids = cls._authorize_posts(
            ip=ip, user_id=user_id, post_ids=post_ids, scope=scope, in_trash=True)
        return {
            cls.encode_post_id(p_id): PurgePost(ip=ip, user_id=user_id, post_id=p_id)
            for p_id in unique_post_ids
        }

    @classmethod
    def get_trash(
        cls,
        ip: str,
        user_id: UUID,
        page_number: int,
        load_post_number: int,
        scope: Literal["global", "group"] = "global",
        requester_group_id: UUID | None = None,
    ) -> dict[str, list[dict[str, str | datetime | None]] | int]:
        """
        A kuka tartalma lapozva. Saját törölt bejegyzéseidet mindig látod, másokét csak akkor,
        ha van `*.delete.other` jogosultságod az adott scope-on.
        """
        if scope == "group":
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip, message="A csoportos kuka lekérdezéséhez a requester_group_id kötelező.", extra={})
            scope_filter = and_(
                post_model.Post.is_global.is_(False), post_model.Post.group_id == requester_group_id)
            can_see_other = cls._has_group_permission(
                ip=ip, user_id=user_id, group_id=requester_group_id,
                group_permission_name=cls._GROUP_PERMISSION_DELETE_OTHER)
        else:
            scope_filter = post_model.Post.is_global.is_(True)
            can_see_other = cls._has_global_permission(
                ip=ip, user_id=user_id, permission_name=cls._PERMISSION_DELETE_OTHER_GLOBAL)
        filters = and_(scope_filter, post_model.Post.deleted_at.is_not(None))
        if not can_see_other:
            filters = and_(filters, post_model.Post.author_id == user_id)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    total = Session.query(post_model.Post).where(filters).count()
                    rows = (
                        Session.query(post_model.Post)
                        .where(filters)
                        .order_by(post_model.Post.deleted_at.desc())
                        .limit(load_post_number)
                        .offset((page_number - 1) * load_post_number)
                        .all()
                    )
                    posts: list[dict[str, str | datetime | None]] = [
                        {
                            "post_id": cls.encode_post_id(row.id),
                            "title": row.title,
                            "author_id": UserID().encode(row.author_id) if row.author_id else None,
                            "deleted_at": row.deleted_at,
                            "deleted_by": UserID().encode(row.deleted_by) if row.deleted_by else None,
                            "purge_after": (
                                row.deleted_at + timedelta(days=config.POST_TRASH_RETENTION_DAYS)
                                if row.deleted_at else None),
                        }
                        for row in rows
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Hiba történt a bejegyzés-kuka lekérdezése közben.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        return {
            "posts": posts,
            "total_posts": total,
            "total_pages": math.ceil(total / load_post_number),
            "current_page": page_number,
        }

    @classmethod
    def mark_read(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        requester_group_id: UUID | None = None,
    ) -> int:
        """
        Olvasottnak jelöli a bejegyzéseket. Csak olyan publikált bejegyzés jelölhető, amit a
        felhasználó láthat; a saját bejegyzés eleve olvasottnak számít, ezt kihagyjuk.
        """
        unique_post_ids = list(dict.fromkeys(post_ids))
        if not unique_post_ids:
            raise ValidationError(ip=ip, message="A bejegyzések listája üres.", extra={})
        if len(unique_post_ids) > 100:
            raise ValidationError(ip=ip, message="Egyszerre legfeljebb 100 bejegyzés jelölhető olvasottnak.", extra={})
        user_groups = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)
        to_mark: list[UUID] = []
        for post_id in unique_post_ids:
            db_post = GetAllParameter(ip=ip, post_id=post_id)
            cls._validate_get_access(
                ip=ip, db_post=db_post, user_id=user_id, requester_group_id=requester_group_id,
                user_groups=user_groups, post_id=post_id)
            if db_post.status != PostStatus.PUBLISHED.value:
                raise ValidationError(ip=ip, message="Csak publikált bejegyzés jelölhető olvasottnak.", extra={"post_id": str(post_id)})
            if db_post.author_id != user_id:
                to_mark.append(post_id)
        return MarkPostsRead(ip=ip, user_id=user_id, post_ids=to_mark)

    @classmethod
    def get_unread_count(
        cls,
        ip: str,
        user_id: UUID,
        scope: Literal["all", "global", "group"] = "all",
        requester_group_id: UUID | None = None,
    ) -> int:
        """A felhasználó számára látható, publikált, nem saját és még nem olvasott bejegyzések száma."""
        user_group = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)
        filters = cls._build_panel_filters(
            ip=ip, scope=scope, requester_group_id=requester_group_id, user_group=user_group,
            user_id=user_id, status=PostStatus.PUBLISHED.value)
        already_read = exists().where(PostRead.post_id == post_model.Post.id, PostRead.user_id == user_id)
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    return Session.scalar(
                        select(func.count()).select_from(post_model.Post)
                        .where(filters, post_model.Post.author_id != user_id, ~already_read)) or 0
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Hiba történt az olvasatlan bejegyzések számlálásakor.",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})

    @classmethod
    def get_readers(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
        page_number: int,
        limit: int,
        scope: Literal["global", "group"] = "global",
        requester_group_id: UUID | None = None,
    ) -> dict[str, list[dict[str, str | datetime | None]] | int]:
        """
        Az olvasók listája (személyes adat): csak a bejegyzés szerzője vagy a
        `*.modify.other` joggal rendelkezők kérhetik le.
        """
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        cls._validate_modify_scope(
            ip=ip, db_post=db_post, scope=scope, is_global=None, group_id=None,
            requester_group_id=requester_group_id, post_id=post_id)
        cls._check_modify_permission(
            ip=ip, user_id=user_id, db_post=db_post, scope=scope, post_id=post_id)
        total, rows = GetPostReaders(ip=ip, post_id=post_id, page_number=page_number, limit=limit)
        user_cover = UserID()
        return {
            "readers": [
                {
                    "user_id": user_cover.encode(reader_id),
                    "name": GetUserFullName(ip=ip, user_id=reader_id),
                    "read_at": read_at,
                }
                for reader_id, read_at in rows
            ],
            "total_readers": total,
            "current_page": page_number,
        }

    @classmethod
    def pin_post(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
        pinned: bool,
        scope: Literal["global", "group"] = "global",
        requester_group_id: UUID | None = None,
    ) -> bool:
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        if scope == "global":
            if db_post.is_global is not True:
                raise ValidationError(
                    ip=ip, message="A kitűzendő bejegyzés nem globális.", extra={"post_id": str(post_id)})
        else:
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip, message="A csoportos bejegyzés kitűzéséhez a requester_group_id kötelező.", extra={})
            if db_post.is_global is not False or db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message="A bejegyzés nem a kérésben megadott csoporthoz tartozik.",
                    extra={"post_id": str(post_id), "requester_group_id": str(requester_group_id)},
                )
        logger.info(ip, {"pinned": pinned, "user_id": str(user_id), "post_id": str(post_id)}, "Kitűzés módosítása.")
        return PinPost(ip=ip, post_id=post_id, pinned=pinned)

    @classmethod
    def _validate_get_access(
        cls,
        *,
        ip: str,
        db_post: post_model.Post,
        user_id: UUID,
        requester_group_id: UUID | None,
        user_groups: list[UUID],
        post_id: UUID,
    ) -> None:
        if db_post.status in _AUTHOR_ONLY_STATUSES and db_post.author_id != user_id:
            raise PermissionDeniedError(
                ip=ip,
                message="A vázlat, az időzített és a jóváhagyásra váró bejegyzés csak a szerzője számára érhető el.",
                extra={"post_id": str(post_id)},
            )
        if db_post.is_global is False:
            if db_post.group_id is None:
                raise ValidationError(
                    ip=ip,
                    message=(
                        "A bejegyzés hibás állapotban van: nem globális, de nincs hozzárendelt csoport."
                    ),
                    extra={},
                )
            if isinstance(requester_group_id, UUID) and db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message="A bejegyzés nem a kérésben megadott csoporthoz tartozik.",
                    extra={"post_id": str(post_id), "requester_group_id": str(requester_group_id)},
                )
            if db_post.group_id not in user_groups and db_post.author_id != user_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message="Nincs jogosultságod a bejegyzés megtekintéséhez.",
                    extra={"post_id": str(post_id)},
                )

    @classmethod
    def _resolve_category_name(
        cls,
        *,
        ip: str,
        db_post: post_model.Post,
    ) -> str | None:
        if isinstance(db_post.category_id, UUID):
            try:
                return next(
                    (
                        category.name
                        for category in GetPostCategory(
                            ip=ip,
                            post_category_id=db_post.category_id,
                            limit=1,
                        )
                    ),
                    None,
                )
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                return None
        return None

    @classmethod
    def get_post(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
        requester_group_id: UUID | None = None,
        read_post_ids: set[UUID] | None = None,
    ) -> dict[str, dict[str, str | bool | datetime | None | dict[str, str | None] | list[dict[str, str]]] | dict[str, UUID | str | None]] | None:
        db_post = GetAllParameter(ip=ip, post_id=post_id)

        user_groups: list[UUID] = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)

        cls._validate_get_access(
            ip=ip,
            db_post=db_post,
            user_id=user_id,
            requester_group_id=requester_group_id,
            user_groups=user_groups,
            post_id=post_id,
        )

        db_post_category_name = cls._resolve_category_name(ip=ip, db_post=db_post)
        category_id_cover = PostCategoryIDCover()

        result: dict[
            str,
            dict[str, str | bool | datetime | None |
                 dict[str, str | None] | list[dict[str, str]]] | dict[str, UUID | str | None]
        ] = {
            "post": {
                "post_id": cls.encode_post_id(post_id),
                "post_uuid": str(post_id),
                "title": db_post.title,
                "content": db_post.content,
                "status": db_post.status,
                "publish_at": db_post.publish_at,
                "expires_at": db_post.expires_at,
                "comments_enabled": db_post.comments_enabled,
                "is_read": db_post.author_id == user_id or post_id in (
                    read_post_ids if read_post_ids is not None
                    else GetReadPostIds(ip=ip, user_id=user_id, post_ids=[post_id])),
                "is_pinned": db_post.is_pinned,
                "review": cls._review_info(ip, db_post, user_id, post_id),
                "links": [
                    {"type": link.entity_type, "id": encode_entity_id(link.entity_type, link.entity_id),
                     "label": link.label}
                    for link in GetPostLinks(ip=ip, post_id=post_id, group_id=db_post.group_id)
                ],
                "tags": [
                    {"tag_id": PostTagIDCover().encode(tag_id), "name": name}
                    for tag_id, name in GetTagsOfPost(ip=ip, post_id=post_id)
                ],
                "is_global": db_post.is_global,
                "group_id": GroupID().encode(db_post.group_id)
                if isinstance(db_post.group_id, UUID)
                else None,
                "author": {
                    "id": UserID().encode(db_post.author_id),
                    "name": GetUserFullName(ip=ip, user_id=db_post.author_id)
                },
                "created_at": db_post.created_at,
                "updated_at": db_post.updated_at,
            }
        }

        if isinstance(db_post_category_name, str):
            result["category"] = {
                "category_id": category_id_cover.encode(db_post.category_id)
                if isinstance(db_post.category_id, UUID)
                else None,
                "category_name": db_post_category_name,
            }

        logger.info(ip, {"post_id": str(post_id), "user_id": str(user_id)}, "Bejegyzés sikeresen lekérdezve.")
        return result

    @classmethod
    def _build_panel_filters(
        cls,
        *,
        ip: str,
        scope: Literal["all", "global", "group"],
        requester_group_id: UUID | None,
        user_group: list[UUID],
        user_id: UUID,
        status: str | None = None,
        tag_id: UUID | None = None,
    ):
        filters = cls._build_status_filters(
            ip=ip, scope=scope, requester_group_id=requester_group_id,
            user_group=user_group, user_id=user_id, status=status)
        if tag_id is not None:
            filters = and_(
                filters,
                post_model.Post.id.in_(select(PostTagLink.post_id).where(PostTagLink.tag_id == tag_id)))
        return filters

    @classmethod
    def _build_status_filters(
        cls,
        *,
        ip: str,
        scope: Literal["all", "global", "group"],
        requester_group_id: UUID | None,
        user_group: list[UUID],
        user_id: UUID,
        status: str | None = None,
    ):
        scope_filter = cls._build_scope_filter(
            ip=ip, scope=scope, requester_group_id=requester_group_id,
            user_group=user_group, user_id=user_id)
        not_deleted = post_model.Post.deleted_at.is_(None)
        # A lejárt publikált bejegyzés akkor is rejtve marad, ha az ütemező még nem archiválta.
        live_published = and_(
            post_model.Post.status == PostStatus.PUBLISHED.value,
            or_(post_model.Post.expires_at.is_(None), post_model.Post.expires_at > datetime.now(config.Timezone_OBJ)))
        if status is not None:
            status = cls._validate_status(ip=ip, status=status)
            if status == PostStatus.PUBLISHED.value:
                return and_(scope_filter, not_deleted, live_published)
            # draft / archived: csak a saját bejegyzések
            return and_(
                scope_filter, not_deleted, post_model.Post.status == status,
                post_model.Post.author_id == user_id)
        # Alapértelmezés: publikált + a saját vázlatok és időzítettek; az archivált rejtve marad.
        return and_(
            scope_filter,
            not_deleted,
            or_(
                live_published,
                and_(
                    post_model.Post.status.in_(_AUTHOR_ONLY_STATUSES),
                    post_model.Post.author_id == user_id),
            ),
        )

    @classmethod
    def _build_scope_filter(
        cls,
        *,
        ip: str,
        scope: Literal["all", "global", "group"],
        requester_group_id: UUID | None,
        user_group: list[UUID],
        user_id: UUID,
    ):
        if scope == "global":
            return post_model.Post.is_global.is_(True)
        elif scope == "group":
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés panel lekérdezéséhez a requester_group_id kötelező.",
                    extra={},
                )
            return and_(
                post_model.Post.is_global.is_(False),
                post_model.Post.group_id == requester_group_id,
                or_(
                    post_model.Post.group_id.in_(user_group),
                    post_model.Post.author_id == user_id,
                ),
            )
        else:
            return or_(
                post_model.Post.is_global.is_(True),
                post_model.Post.group_id.in_(user_group),
                post_model.Post.author_id == user_id,
            )

    @classmethod
    def _paginate_posts(
        cls,
        *,
        ip: str,
        filters,
        load_post_number: int,
        offset: int,
        page_number: int,
    ) -> tuple[int, int, list[UUID]]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    total_posts = Session.query(post_model.Post).where(filters).count()
                    if total_posts == 0:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A felhasználó számára nem található egyetlen bejegyzés sem.",
                            extra={},
                        )

                    total_pages = math.ceil(total_posts / load_post_number)
                    if page_number > total_pages:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A megadott oldalszámon nem található bejegyzés.",
                            extra={},
                        )

                    db_post_ids = (
                        Session.query(post_model.Post.id)
                        .where(filters)
                        .order_by(
                            post_model.Post.is_pinned.desc(),
                            post_model.Post.pinned_at.desc().nulls_last(),
                            post_model.Post.created_at.desc())
                        .limit(load_post_number)
                        .offset(offset)
                        .all()
                    )
                    post_ids = [post_id for (post_id,) in db_post_ids]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a bejegyzések panelnézetének lekérdezése közben.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                )
        return total_posts, total_pages, post_ids

    @classmethod
    def GetPostPanel(
        cls,
        ip: str,
        user_id: UUID,
        page_number: int,
        load_post_number: int,
        scope: Literal["all", "global", "group"] = "all",
        requester_group_id: UUID | None = None,
        status: str | None = None,
        tag_id: UUID | None = None,
    ) -> dict[
        str,
        list[
            dict[
                str,
                dict[str, str | bool | datetime | None | dict[str, str | None] | list[dict[str, str]]]
                | dict[str, UUID | str | None],
            ]
            | None
        ]
        | int,
    ] | None:
        result: list[
            dict[
                str,
                dict[str, str | bool | datetime | None |
                     dict[str, str | None] | list[dict[str, str]]] | dict[str, UUID | str | None],
            ]
            | None
        ] = []

        if page_number <= 0:
            raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
        if load_post_number <= 0:
            raise ValidationError(
                ip=ip, message="A betölthető bejegyzések száma legalább 1 kell legyen.", extra={})
        if load_post_number > 100:
            raise ValidationError(
                ip=ip,
                message="Egy oldalon legfeljebb 100 bejegyzés kérhető le.",
                extra={},
            )

        user_group: list[UUID] = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id, raise_if_empty=False)

        offset = (page_number - 1) * load_post_number

        filters = cls._build_panel_filters(
            ip=ip,
            scope=scope,
            requester_group_id=requester_group_id,
            user_group=user_group,
            user_id=user_id,
            status=status,
            tag_id=tag_id,
        )

        total_posts, total_pages, post_ids = cls._paginate_posts(
            ip=ip,
            filters=filters,
            load_post_number=load_post_number,
            offset=offset,
            page_number=page_number,
        )

        read_post_ids = GetReadPostIds(ip=ip, user_id=user_id, post_ids=post_ids)
        for post_id in post_ids:
            result.append(
                cls.get_post(
                    ip=ip,
                    user_id=user_id,
                    post_id=post_id,
                    requester_group_id=requester_group_id,
                    read_post_ids=read_post_ids,
                )
            )

        return {
            "posts": result,
            "total_posts": total_posts,
            "total_pages": total_pages,
            "current_page": page_number,
        }
