from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi_limiter.depends import RateLimiter

from core import (
    AuthenticationError,
    MissingPrerequisites,
    PermissionDeniedError,
    ValidationError,
)
from schemas.IN import (
    CreateGroupCalendarEvent,
    CreatePost,
    DeleteGlobalGroupCalendarEvent,
    DeletePost,
    GetPost,
    GetPostPanel,
    ModifyGroupCalendarEvent,
)
from services.auth.token.access import AccessTokenUserID
from services.group import Group
from services.permissions import RequiredPermissions
from services.post.post import PostServices
from services.post.utils.get.category.cover import PostCategoryIDCover

app = APIRouter(
    prefix="/v1/global",
    tags=["Global"],
    dependencies=[Depends(RateLimiter(times=200, minutes=5))],
)


class Global_Api:
    def __init__(self) -> None:
        self.GROUP = Group()
        self.POST = PostServices()
        self._register_api_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = request.headers.get("x-forwarded-for")
        if isinstance(ip, str) and ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    @staticmethod
    def _to_uuid(ip: str, raw_value: str, field_name: str) -> UUID:
        try:
            return UUID(raw_value)
        except (ValueError, TypeError):
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes UUID.")

    def _register_api_routes(self) -> None:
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

        @app.post("/post/create", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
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
                ip=ip,
                user_id=user_id,
                title=user.title,
                content=user.content,
                is_global=True,
                group_id=None,
                category_id=category_id,
            )
            return {"post_id": str(post_id), "is_global": True}

        @app.post("/post/delete", dependencies=[Depends(RateLimiter(times=50, minutes=5))])
        @RequiredPermissions("post.delete.global")
        def deleteglobalpost(user: DeletePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.POST.delete_post(
                ip=ip,
                user_id=user_id,
                post_ids=user.post_id,
                scope="global",
            )
            return {
                "deleted": {str(post_id): result for post_id, result in deleted.items()},
                "scope": "global",
            }

        @app.post("/post/get", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredPermissions("post.get.global")
        def getglobalpost(user: GetPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self._to_uuid(ip=ip, raw_value=user.post_id, field_name="post_id")
            post = self.POST.get_post(ip=ip, user_id=user_id, post_id=post_id)
            if not isinstance(post, dict) or post.get("post", {}).get("is_global") is not True:
                raise PermissionDeniedError(
                    ip=ip,
                    message=f"A kért bejegyzés nem globális. (POST_ID:{post_id})",
                )
            return post

        @app.post("/post/panel", dependencies=[Depends(RateLimiter(times=120, minutes=2))])
        @RequiredPermissions("post.get.global")
        def getglobalpostpanel(user: GetPostPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.GetPostPanel(
                ip=ip,
                user_id=user_id,
                page_number=user.page_number,
                load_post_number=user.load_post_number,
                scope="global",
            )


Global_Api()
