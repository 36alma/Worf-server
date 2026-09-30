from datetime import datetime
from typing import Literal
from uuid import UUID
import math

from sqlalchemy import and_, or_
from sqlalchemy.exc import SQLAlchemyError

from core import (
    DatabaseError,
    MissingPrerequisites,
    PermissionDeniedError,
    RecordNotFoundError,
    ValidationError,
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
from services.post.utils.create.post import CreatePost
from services.post.utils.delete.post import DeletePost
from services.post.utils.get.all import GetAllParameter
from services.post.utils.get.category.all_parameter import GetPostCategory
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.post.utils.get.post_id_cover import PostIDCover
from services.post.utils.modify.category import ModifyPostCategory
from services.post.utils.modify.post import ModifyPost
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from conf.notifiers.structures.post.post_created import PostCreated as PostCreatedNotifier
from services.group.utils.get.member.group_member_all_from_group_id import GetGroupMemberAllFromGroupID
from services.group.utils.get.group_name import GetGroupName
from services.notifiers import Notifiers
import asyncio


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
                    message=(
                        f"(USER_ID:{user_id}) Hiba történt a felhasználó szerepkörének "
                        f"lekérdezése közben. HIBA: {exc}"
                    ),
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
                    message=(
                        f"(USER_ID:{user_id}) Hiba történt a globális jogosultság "
                        f"ellenőrzésekor ({permission_name}). HIBA: {exc}"
                    ),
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
                    message=(
                        f"(USER_ID:{user_id} GROUP_ID:{group_id}) Hiba történt a "
                        f"csoportjogosultság ellenőrzésekor ({group_permission_name}). "
                        f"HIBA: {exc}"
                    ),
                )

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
    ) -> None | str:
        _group_id = None
        if is_global is False and isinstance(group_id, str):
            _group_id = GroupID().decode(group_id)
        elif is_global is True and isinstance(group_id, str):
            raise ValidationError(
                ip=ip,
                message="A globális bejegyzésnek nem lehet csoporthoz kötni.",
            )

        elif is_global is False and group_id is None:
            raise MissingPrerequisites(
                ip=ip,
                message=(
                    "Ha nem globális bejegyzést hoz létre, akkor a csoport "
                    "azonosítója nem lehet None."
                ),
            )

        db_post_id = CreatePost(
            ip=ip,
            title=title,
            content=content,
            is_global=is_global,
            group_id=_group_id,
            category_id=category_id,
            author_id=user_id,
        )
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
            logger.error(
                ip=ip,
                e=f"(USER_ID:{user_id}) Post created notification send failed. {e}")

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
                    message=f"A módosítandó bejegyzés nem globális. (POST_ID:{post_id})",
                )
            if is_global is False:
                raise ValidationError(
                    ip=ip,
                    message=(
                        "Globális bejegyzés global végponton nem állítható át "
                        "csoportos bejegyzéssé."
                    ),
                )
            if isinstance(group_id, UUID):
                raise ValidationError(
                    ip=ip,
                    message="Globális bejegyzéshez nem adható group_id.",
                )
        else:
            if db_post.is_global is not False:
                raise ValidationError(
                    ip=ip,
                    message=f"A módosítandó bejegyzés nem csoportos. (POST_ID:{post_id})",
                )
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés módosításához a requester_group_id kötelező.",
                )
            if db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message=(
                        "A bejegyzés nem a kérésben megadott csoporthoz tartozik. "
                        f"(POST_ID:{post_id} GROUP_ID:{requester_group_id})"
                    ),
                )
            if is_global is True:
                raise ValidationError(
                    ip=ip,
                    message="Csoportos bejegyzés group végponton nem állítható globálisra.",
                )
            if isinstance(group_id, UUID) and group_id != requester_group_id:
                raise ValidationError(
                    ip=ip,
                    message="A bejegyzés group_id mezője nem módosítható másik csoportra.",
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
                message=(
                    "Nincs jogosultságod más felhasználó bejegyzésének módosítására. "
                    f"(POST_ID:{post_id})"
                ),
            )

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
    ) -> list[str] | None:
        db_post = GetAllParameter(ip=ip, post_id=post_id)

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

        return ModifyPost(
            ip=ip,
            post_id=post_id,
            title=title,
            content=content,
            is_global=is_global,
            group_id=group_id,
            category_id=category_id,
            author_id=author_id,
        )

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

            if scope == "global" and db_post.is_global is not True:
                unauthorized_post_ids.append(p_id)
                continue
            if scope == "group" and db_post.is_global is not False:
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
                message=(
                    "Nincs jogosultságod ezeknek a bejegyzéseknek a törléséhez: "
                    f"{', '.join(str(pid) for pid in unauthorized_post_ids)}"
                ),
            )

    @classmethod
    def delete_post(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[str, Literal[True] | None]:
        if not post_ids:
            raise ValidationError(ip=ip, message="A törlendő bejegyzések listája üres.")

        # Többször beadott azonosítókat egyszer kezelünk.
        unique_post_ids = list(dict.fromkeys(post_ids))
        result: dict[str, Literal[True] | None] = {}
        can_delete_other_global_posts = cls._has_global_permission(
            ip=ip,
            user_id=user_id,
            permission_name=cls._PERMISSION_DELETE_OTHER_GLOBAL,
        )
        try:
            requester_group_ids = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id)
        except RecordNotFoundError:
            requester_group_ids = []
        group_permission_cache: dict[UUID, bool] = {}

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_posts = (
                        Session.query(post_model.Post)
                        .filter(post_model.Post.id.in_(unique_post_ids))
                        .all()
                    )

                    db_posts_by_id = {db_post.id: db_post for db_post in db_posts}
                    missing_post_ids = [
                        p_id for p_id in unique_post_ids if p_id not in db_posts_by_id
                    ]
                    if missing_post_ids:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A következő bejegyzések nem találhatók: "
                                f"{', '.join(str(pid) for pid in missing_post_ids)}"
                            ),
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
                    message=(
                        "Hiba történt a törlendő bejegyzések ellenőrzése közben. "
                        f"HIBA: {exc}"
                    ),
                )

        for p_id in unique_post_ids:
            result[cls.encode_post_id(p_id)] = DeletePost(
                ip=ip,
                user_id=user_id,
                post_id=p_id,
            )

        return result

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
        if db_post.is_global is False:
            if db_post.group_id is None:
                raise ValidationError(
                    ip=ip,
                    message=(
                        "A bejegyzés hibás állapotban van: nem globális, de nincs hozzárendelt csoport."
                    ),
                )
            if isinstance(requester_group_id, UUID) and db_post.group_id != requester_group_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message=(
                        "A bejegyzés nem a kérésben megadott csoporthoz tartozik. "
                        f"(POST_ID:{post_id} GROUP_ID:{requester_group_id})"
                    ),
                )
            if db_post.group_id not in user_groups and db_post.author_id != user_id:
                raise PermissionDeniedError(
                    ip=ip,
                    message=(
                        "Nincs jogosultságod a bejegyzés megtekintéséhez. "
                        f"(POST_ID:{post_id})"
                    ),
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
            except RecordNotFoundError:
                return None
        return None

    @classmethod
    def get_post(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
        requester_group_id: UUID | None = None,
    ) -> dict[str, dict[str, str | bool | datetime | None | dict[str, str | None]] | dict[str, UUID | str | None]] | None:
        db_post = GetAllParameter(ip=ip, post_id=post_id)

        user_groups: list[UUID] = []
        try:
            user_groups = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id)
        except RecordNotFoundError:
            user_groups = []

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
                 dict[str, str | None]] | dict[str, UUID | str | None]
        ] = {
            "post": {
                "post_id": cls.encode_post_id(post_id),
                "post_uuid": str(post_id),
                "title": db_post.title,
                "content": db_post.content,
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

        logger.info(
            ip=ip,
            e=(
                f"(POST_ID:{post_id}) (USER_ID:{user_id}) "
                "Bejegyzés sikeresen lekérdezve."
            ),
        )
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
    ):
        if scope == "global":
            return post_model.Post.is_global.is_(True)
        elif scope == "group":
            if not isinstance(requester_group_id, UUID):
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés panel lekérdezéséhez a requester_group_id kötelező.",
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
                        )

                    total_pages = math.ceil(total_posts / load_post_number)
                    if page_number > total_pages:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A megadott oldalszámon nem található bejegyzés.",
                        )

                    db_post_ids = (
                        Session.query(post_model.Post.id)
                        .where(filters)
                        .order_by(post_model.Post.created_at.desc())
                        .limit(load_post_number)
                        .offset(offset)
                        .all()
                    )
                    post_ids = [post_id for (post_id,) in db_post_ids]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Hiba történt a bejegyzések panelnézetének lekérdezése közben. "
                        f"HIBA: {exc}"
                    ),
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
    ) -> dict[
        str,
        list[
            dict[
                str,
                dict[str, str | bool | datetime | None | dict[str, str | None]]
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
                     dict[str, str | None]] | dict[str, UUID | str | None],
            ]
            | None
        ] = []

        if page_number <= 0:
            raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.")
        if load_post_number <= 0:
            raise ValidationError(
                ip=ip, message="A betölthető bejegyzések száma legalább 1 kell legyen.")
        if load_post_number > 100:
            raise ValidationError(
                ip=ip,
                message="Egy oldalon legfeljebb 100 bejegyzés kérhető le.",
            )

        try:
            user_group: list[UUID] = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id)
        except RecordNotFoundError:
            user_group = []

        offset = (page_number - 1) * load_post_number

        filters = cls._build_panel_filters(
            ip=ip,
            scope=scope,
            requester_group_id=requester_group_id,
            user_group=user_group,
            user_id=user_id,
        )

        total_posts, total_pages, post_ids = cls._paginate_posts(
            ip=ip,
            filters=filters,
            load_post_number=load_post_number,
            offset=offset,
            page_number=page_number,
        )

        for post_id in post_ids:
            result.append(
                cls.get_post(
                    ip=ip,
                    user_id=user_id,
                    post_id=post_id,
                    requester_group_id=requester_group_id,
                )
            )

        return {
            "posts": result,
            "total_posts": total_posts,
            "total_pages": total_pages,
            "current_page": page_number,
        }
