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
    ModifyPost,
    ModifyGroupCalendarEvent,
    ModifyPostCategory,
)
from services.auth.token.access import AccessTokenUserID
from services.group import Group
from services.permissions import RequiredPermissions
from services.post.post import PostServices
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

    def _register_api_routes(self) -> None:
        @app.post("/calendar/event/create")
        @RequiredPermissions("global.calendar.event.create")
        # pyright: ignore[reportUnusedFunction]
        def createglobalgroupcalendarevent(user: CreateGroupCalendarEvent, request: Request):
            ip = self._get_ip(request)
            return self.GROUP.creategroupcalendarevent(ip=ip, group=user, force_global=True)

        @app.post("/calendar/event/modify")
        @RequiredPermissions("global.calendar.event.modify")
        # pyright: ignore[reportUnusedFunction]
        def modifyglobalgroupcalendarevent(user: ModifyGroupCalendarEvent, request: Request):
            ip = self._get_ip(request)
            return self.GROUP.modifygroupcalendarevent(ip=ip, group=user, force_global=True)

        @app.post("/calendar/event/delete")
        @RequiredPermissions("global.calendar.event.delete")
        # pyright: ignore[reportUnusedFunction]
        def deleteglobalgroupcalendarevent(user: DeleteGlobalGroupCalendarEvent, request: Request):
            ip = self._get_ip(request)
            return self.GROUP.deleteglobalgroupcalendarevent(ip=ip, group=user)

        @app.post("/post/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.create.global")
        # pyright: ignore[reportUnusedFunction]
        def createglobalpost(user: CreatePost, request: Request):
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            if not isinstance(user.category_id, str) or not user.category_id.strip(
            ):  # pyright: ignore[reportUnnecessaryIsInstance]
                raise MissingPrerequisites(
                    ip=ip,
                    message="A globális bejegyzés létrehozásához a category_id kötelező.",
                )

            category_id = PostCategoryIDCover().decode(user.category_id)
            post_id = self.POST.create_post(
                ip=ip,
                user_id=user_id,
                title=user.title,
                content=user.content,
                is_global=True,
                group_id=None,
                category_id=category_id,
            )
            return {"post_id": post_id, "is_global": True}

        @app.post("/post/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.delete.global")
        # pyright: ignore[reportUnusedFunction]
        def deleteglobalpost(user: DeletePost, request: Request):
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.POST.delete_post(
                ip=ip,
                user_id=user_id,
                post_ids=[
                    self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id)
                    for post_id in user.post_id
                ],
                scope="global",
            )
            return {
                "deleted": deleted,
                "scope": "global",
            }

        @app.post("/post/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.modify.global")
        # pyright: ignore[reportUnusedFunction]
        def modifyglobalpost(user: ModifyPost, request: Request):
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            category_id = None
            if isinstance(user.category_id, str) and user.category_id.strip():
                category_id = PostCategoryIDCover().decode(user.category_id)

            changes = self.POST.modify_post(
                ip=ip,
                user_id=user_id,
                post_id=post_id,
                scope="global",
                title=user.title,
                content=user.content,
                is_global=user.is_global,
                category_id=category_id,
                author_id=self._decode_optional_user_id(ip=ip, raw_value=user.author_id),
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
                    ip=ip,
                    message=f"A kért bejegyzés nem globális. (POST_ID:{post_id})",
                )
            return post

        @app.post("/post/panel", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.get.global")
        # pyright: ignore[reportUnusedFunction]
        def getglobalpostpanel(user: GetPostPanel, request: Request):
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.GetPostPanel(
                ip=ip,
                user_id=user_id,
                page_number=user.page_number,
                load_post_number=user.load_post_number,
                scope="global",
            )

        @app.post("/post/category/create", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.create.global")
        # pyright: ignore[reportUnusedFunction]
        def createglobalpostcategory(user: CreatePostCategory, request: Request):
            ip = self._get_ip(request)
            post_category_id = self.POST.create_post_category(
                ip=ip,
                name=user.name,
                description=user.description,
                created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
            )
            return {"post_category_id": post_category_id}

        @app.post("/post/category/modify", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.modify.global")
        # pyright: ignore[reportUnusedFunction]
        def modifyglobalpostcategory(user: ModifyPostCategory, request: Request):
            ip = self._get_ip(request)
            changes = self.POST.modify_post_category(
                ip=ip,
                post_category_id=user.post_category_id,
                name=user.name,
                description=user.description,
                created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
            )
            return {"post_category_id": user.post_category_id, "changes": changes}

        @app.post("/post/category/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions("post.category.delete.global")
        # pyright: ignore[reportUnusedFunction]
        def deleteglobalpostcategory(user: DeletePostCategory, request: Request):
            ip = self._get_ip(request)
            return {"deleted": self.POST.delete_post_category(
                ip=ip, post_category_id=user.post_category_id)}

        @app.post("/post/category/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions("post.category.get.global")
        # pyright: ignore[reportUnusedFunction]
        def getglobalpostcategory(user: GetPostCategory, request: Request):
            ip = self._get_ip(request)
            return {
                "post_categories": self.POST.get_post_category(
                    ip=ip,
                    post_category_id=user.post_category_id,
                    name=user.name,
                    description=user.description,
                    created_by=self._decode_optional_user_id(ip=ip, raw_value=user.created_by),
                    limit=user.limit,
                )
            }


Global_Api()
