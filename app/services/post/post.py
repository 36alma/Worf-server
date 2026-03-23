from datetime import datetime
from typing import Literal, Optional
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
    group_role_permission_model,
    group_roles_model,
    permission_model,
    post_model,
    role_model,
    role_permission_model,
    user_model,
)
from services.group.utils.get.group_id import GroupID
from services.group.utils.get.member.group_member_all_group_from_user_id import (
    GetGroupMemberAllGroupFromUserID,
)
from services.post.utils.create.post import CreatePost
from services.post.utils.delete.post import DeletePost
from services.post.utils.get.all import GetAllParameter
from services.post.utils.get.category.all_parameter import GetPostCategory
from services.user.utils.get.user_id_corver import UserID


class PostServices:
    _PERMISSION_DELETE_OTHER_GLOBAL = "post.delete.other.global"
    _GROUP_PERMISSION_DELETE_OTHER = "group.post.delete.other"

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
        user_role_name = cls._get_user_role_name(ip=ip, user_id=user_id)
        if not isinstance(user_role_name, str):
            return False

        role_name_variants = {
            user_role_name,
            user_role_name.lower(),
            user_role_name.upper(),
            user_role_name.title(),
        }

        with SessionLocal() as Session:
            try:
                with Session.begin():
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
                            group_roles_model.GroupRoles.name.in_(list(role_name_variants)),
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
        group_id: Optional[str],
        category_id: UUID,
    ) -> None | UUID:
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

        return CreatePost(
            ip=ip,
            title=title,
            content=content,
            is_global=is_global,
            group_id=_group_id,
            category_id=category_id,
            author_id=user_id,
        )

    @classmethod
    def delete_post(
        cls,
        ip: str,
        user_id: UUID,
        post_ids: list[UUID],
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[UUID, Literal[True] | None]:
        if not post_ids:
            raise ValidationError(ip=ip, message="A törlendő bejegyzések listája üres.")

        # Többször beadott azonosítókat egyszer kezelünk.
        unique_post_ids = list(dict.fromkeys(post_ids))
        result: dict[UUID, Literal[True] | None] = {}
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
                        post_id for post_id in unique_post_ids if post_id not in db_posts_by_id
                    ]
                    if missing_post_ids:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "A következő bejegyzések nem találhatók: "
                                f"{', '.join(str(post_id) for post_id in missing_post_ids)}"
                            ),
                        )

                    unauthorized_post_ids: list[UUID] = []
                    for post_id in unique_post_ids:
                        db_post = db_posts_by_id[post_id]

                        if scope == "global" and db_post.is_global is not True:
                            unauthorized_post_ids.append(post_id)
                            continue
                        if scope == "group" and db_post.is_global is not False:
                            unauthorized_post_ids.append(post_id)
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

                        unauthorized_post_ids.append(post_id)
                    if unauthorized_post_ids:
                        raise PermissionDeniedError(
                            ip=ip,
                            message=(
                                "Nincs jogosultságod ezeknek a bejegyzéseknek a törléséhez: "
                                f"{', '.join(str(post_id) for post_id in unauthorized_post_ids)}"
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Hiba történt a törlendő bejegyzések ellenőrzése közben. "
                        f"HIBA: {exc}"
                    ),
                )

        for post_id in unique_post_ids:
            result[post_id] = DeletePost(ip=ip, user_id=user_id, post_id=post_id)

        return result

    @classmethod
    def get_post(
        cls,
        ip: str,
        user_id: UUID,
        post_id: UUID,
    ) -> dict[str, dict[str, str | bool | datetime | None] | dict[str, UUID | str | None]] | None:
        db_post = GetAllParameter(ip=ip, post_id=post_id)

        user_groups: list[UUID] = []
        try:
            user_groups = GetGroupMemberAllGroupFromUserID(ip=ip, user_id=user_id)
        except RecordNotFoundError:
            user_groups = []

        if db_post.is_global is False:
            if db_post.group_id is None:
                raise ValidationError(
                    ip=ip,
                    message=(
                        "A bejegyzés hibás állapotban van: nem globális, de nincs hozzárendelt csoport."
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

        db_post_category_name = None
        if isinstance(db_post.category_id, UUID):
            try:
                db_post_category_name = next(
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
                db_post_category_name = None

        result: dict[
            str,
            dict[str, str | bool | datetime | None] | dict[str, UUID | str | None],
        ] = {
            "post": {
                "title": db_post.title,
                "content": db_post.content,
                "is_global": db_post.is_global,
                "group_id": GroupID().encode(db_post.group_id)
                if isinstance(db_post.group_id, UUID)
                else None,
                "author_id": UserID().encode(db_post.author_id),
                "created_at": db_post.created_at,
                "updated_at": db_post.updated_at,
            }
        }

        if isinstance(db_post_category_name, str):
            result["category"] = {
                "category_id": db_post.category_id,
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
    def GetPostPanel(
        cls,
        ip: str,
        user_id: UUID,
        page_number: int,
        load_post_number: int,
        scope: Literal["all", "global", "group"] = "all",
    ) -> dict[
        str,
        list[
            dict[
                str,
                dict[str, str | bool | datetime | None]
                | dict[str, UUID | str | None],
            ]
            | None
        ]
        | int,
    ] | None:
        result: list[
            dict[
                str,
                dict[str, str | bool | datetime | None] | dict[str, UUID | str | None],
            ]
            | None
        ] = []

        if page_number <= 0:
            raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.")
        if load_post_number <= 0:
            raise ValidationError(ip=ip, message="A betölthető bejegyzések száma legalább 1 kell legyen.")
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
        if scope == "global":
            filters = post_model.Post.is_global.is_(True)
        elif scope == "group":
            filters = and_(
                post_model.Post.is_global.is_(False),
                or_(
                    post_model.Post.group_id.in_(user_group),
                    post_model.Post.author_id == user_id,
                ),
            )
        else:
            filters = or_(
                post_model.Post.is_global.is_(True),
                post_model.Post.group_id.in_(user_group),
                post_model.Post.author_id == user_id,
            )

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

                    db_posts = (
                        Session.query(post_model.Post)
                        .where(filters)
                        .order_by(post_model.Post.created_at.desc())
                        .limit(load_post_number)
                        .offset(offset)
                        .all()
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Hiba történt a bejegyzések panelnézetének lekérdezése közben. "
                        f"HIBA: {exc}"
                    ),
                )

        for db_post in db_posts:
            result.append(cls.get_post(ip=ip, user_id=user_id, post_id=db_post.id))

        return {
            "posts": result,
            "total_posts": total_posts,
            "total_pages": total_pages,
            "current_page": page_number,
        }
