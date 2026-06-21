from schemas.IN import GetUserEditProfilAdmin, UserPre, UserEditProfileAdmin, UserEditProfil, GetUserProfil, GetUserPermission, DeleteUser, CreateUserAdmin
from utils import GetIP
from services.user.user import User as User
from services.permissions import RequiredPermissions
from core import AuthenticationError
from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit
app = APIRouter(prefix="/v1/user", tags=["User"])


class User_API():
    def __init__(self) -> None:
        self.USER = User()
        self._registerRouter()

    def _registerRouter(self):
        @app.get("/prealluser", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredPermissions('user.get.prealluser')
        def getprealluser(user: UserPre, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if user.limit:
                return self.USER.getalluseradminpanel(ip=ip, limit=user.limit)

        @app.post('/admin/editprofile')
        @RequiredPermissions('user.post.edit.admin.userprofil')
        # pyright: ignore[reportUnusedFunction]
        def posteditadminuserprofil(user: UserEditProfileAdmin, request: Request):
            ip = GetIP(request)
            return self.USER.postadminedituserprofil(ip=ip, user=user)

        @app.post('/admin/create')
        @RequiredPermissions('user.post.create.admin.user')
        # pyright: ignore[reportUnusedFunction]
        def createadminuser(user: CreateUserAdmin, request: Request):
            ip = GetIP(request)
            self.USER.createuseradmin(ip=ip, user=user)

        @app.get('/admin/editprofile')
        @RequiredPermissions('user.get.edit.admin.userprofil')
        # pyright: ignore[reportUnusedFunction]
        def geteditadminuserprofil(user: GetUserEditProfilAdmin, request: Request):
            ip = GetIP(request)
            return self.USER.getadminedituserprofil(ip=ip, user=user)

        @app.post('/editprofile')
        @RequiredPermissions('user.post.post.userprofil')
        # pyright: ignore[reportUnusedFunction]
        def postedituserprofil(user: UserEditProfil, request: Request):
            ip = GetIP(request)
            return self.USER.postedituserprofil(ip=ip, user=user)

        @app.get('/editprofile')
        @RequiredPermissions('user.post.post.userprofil')
        # pyright: ignore[reportUnusedFunction]
        def getedituserprofil(user: GetUserProfil, request: Request):
            ip = GetIP(request)
            return self.USER.getedituserprofil(ip=ip, user=user)

        @app.get('/permission')
        # pyright: ignore[reportUnusedFunction]
        def getuserpermission(user: GetUserPermission, request: Request):
            ip = GetIP(request)
            return self.USER.getuserpermission(ip=ip, user=user)

        @app.post(
            '/admin/delete',
            dependencies=[Depends(rate_limit(20, 4))],
            summary="Admin user delete",
            description=(
                "Töröl egy felhasználót admin jogosultsággal. "
                "A kéréshez érvényes Bearer token és a törlendő felhasználó "
                "titkosított `user_id` mezője szükséges."
            ),
            response_description="`True`, ha a felhasználó sikeresen törölve lett.",
        )
        @RequiredPermissions('user.delete.user')
        def deleteuser(user: DeleteUser, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.USER.deleteuser(ip=ip, user=user)


User_API()
