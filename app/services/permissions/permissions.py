from models import permission_model, role_permission_model
from db.session import SessionLocal
from core import (
    RecordNotFoundError, PermissionDeniedError, InsufficientScopeError, AppError,
    AuthenticationError,
)
from functools import wraps
from services.auth.auth_utils import GetUserIdFromJti, JWTTokenDecoded
from services.auth.token.access import AccessTokenCheck, AccessTokenJTI
from typing import Any, Callable
from fastapi import Request
from schemas.IN.bearer import Bearer
from services.permissions.utils.getuserroleid import GetUserRoleID
from uuid import UUID
from utils.ip import get_client_ip


class RequiredPermissions:
    """
    Egy dekorátor, amely egy végponton ellenőrzi, hogy a felhasználó szerepköre
    rendelkezik-e a kért jogosultsággal. A `request` és a `user` (Bearer token)
    argumentumokra támaszkodik, kinyeri a JWT-ből a JTI-t, majd a felhasználó
    azonosítóját és szerepét, végül adatbázisból ellenőrzi, hogy a szerephez
    tartozik-e a megadott jogosultság.

    Példa:
        @router.get("/admin")
        @RequiredPermissions("admin.list")
        async def admin_list(request: Request, user: Bearer):
            return {"ok": True}

    Raises:
        AuthenticationError: ha a request vagy a Bearer token hiányzik.
        AppError: ha a JWT nem olvasható vagy nem nyerhető ki user id.
        RecordNotFoundError: ha a kért jogosultság nem létezik.
        PermissionDeniedError: ha a felhasználó szerepköre nem rendelkezik a jogosultsággal.
    """

    def __init__(self, permission: str) -> None:
        self.permission = permission
        self.ip: str = "Unknown"
        self.bearer: str = ""
        self.jti: str | None = None
        self.user_id: UUID | None = None
        self.user_role_id: UUID | None = None
        self.permission_id: UUID | None = None
        # OAuth 2.1 scope-enforcement: az OAuth-kliens által kiadott token (van `client_id`
        # claim) csak a benne engedélyezett scope-okra jogosít; a natív first-party token
        # (nincs `client_id`) marad tisztán role-alapú (dual-stack kompatibilitás).
        self.token_scopes: set[str] = set()
        self.enforce_scope: bool = False

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any):
            self.__get_parameters(kwargs)
            self.__get_user_id()
            self.__get_user_role_id()
            self.__get_permission_id()

            # SECURITY (OAuth 2.1): a token scope-jának is le kell fednie a kért jogosultságot
            # (AND a role-check mellé), különben a token nem elég jogosult (insufficient_scope,
            # RFC 6750 §3.1 — 403 + WWW-Authenticate error="insufficient_scope").
            if not self.__check_scope():
                raise InsufficientScopeError(
                    ip=self.ip, permission=self.permission,
                    message=f"Insufficient scope for permission '{
                        self.permission}'. (JTI:{self.jti})")

            if self.__check_permission():
                return func(*args, **kwargs)

            raise PermissionDeniedError(
                ip=self.ip, message=f"Permission '{
                    self.permission}' denied. (JTI:{
                    self.jti})")
        return wrapper

    def __check_scope(self) -> bool:
        # Natív first-party token (nincs OAuth `client_id`): csak a role-check dönt.
        if not self.enforce_scope:
            return True
        return self.permission in self.token_scopes

    def __check_permission(self) -> bool:
        with SessionLocal() as db:
            role_permission = db.query(role_permission_model.RolePermission).filter(
                role_permission_model.RolePermission.permission_id == self.permission_id,
                role_permission_model.RolePermission.role_id == self.user_role_id
            ).first()
            return role_permission is not None

    def __get_user_id(self):
        payload = JWTTokenDecoded(self.ip, token=self.bearer)
        if not payload:
            raise AuthenticationError(
                message="A JWT token hiányzik vagy érvénytelen.",
                ip=self.ip
            )
        self.__extract_scopes(payload)
        AccessTokenCheck(ip=self.ip, access_token=self.bearer)()  # SECURITY FIX: VULN-001
        self.jti = AccessTokenJTI(self.ip, self.bearer)
        if self.jti is not None:
            user_id = GetUserIdFromJti(self.ip, self.jti)()
            if isinstance(user_id, UUID):
                self.user_id = user_id
            else:
                raise AppError(
                    message=f"Nem sikerült a felhasználói azonosítót kinyerni a JTI-ből. (JTI:{self.jti})", ip=self.ip)

        else:
            raise AppError(ip=self.ip, message="")

    def __get_user_role_id(self):
        if isinstance(self.user_id, UUID):
            self.user_role_id = GetUserRoleID(ip=self.ip, user_id=self.user_id)
        else:
            raise AppError(
                ip=self.ip,
                message=f"Nem sikerült a felhasználói szerepkört kinyerni. (USER_ID:{
                    self.user_id} JTI:{
                    self.jti})"
            )

    def __get_permission_id(self):
        with SessionLocal() as Session:
            db_permission = Session.query(permission_model.Permission).filter(
                permission_model.Permission.name == self.permission).first()
            if db_permission:
                self.permission_id = db_permission.id
            else:
                raise RecordNotFoundError(
                    ip=self.ip,
                    message=f"A kért jogosultság nem található: {self.permission}. (JTI:{self.jti})"
                )

    def __get_parameters(self, kwargs: Any) -> None:
        request = kwargs.get("request")
        if not isinstance(request, Request):
            raise AppError(
                ip=self.ip,
                message="A 'request' objektum nem található az végpont argumentumai között.")

        self.ip = self.__ip_check(request)

        user_bearer_data = kwargs.get("user")
        # Először a JSON-body Bearer mező (natív kliensek), majd fallback az
        # Authorization: Bearer headerre (OAuth 2.1 / MCP kliensek).
        bearer = self.__safe_get(user_bearer_data) or self.__bearer_from_header(request)
        if not bearer:
            raise AuthenticationError(ip=self.ip, message="A Bearer token nem található.")

        self.bearer = bearer

    def __bearer_from_header(self, request: Request) -> str | None:
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            return header[7:].strip() or None
        return None

    def __ip_check(self, request: Request) -> str:
        ip = get_client_ip(request)  # SECURITY FIX: VULN-008
        if ip:
            return ip

        raise AuthenticationError(ip="Not Found", message="Az IP cím nem található a requestben.")

    def __extract_scopes(self, payload: dict[str, Any]) -> None:
        # OAuth-token ismérve: a `client_id` claim jelenléte. Ilyenkor a `scope` claim
        # (space-elválasztott) korlátozza a jogosultságokat; hiánya = üres scope-halmaz.
        self.enforce_scope = payload.get("client_id") is not None
        scope_claim = payload.get("scope")
        if isinstance(scope_claim, str):
            self.token_scopes = {s for s in scope_claim.split() if s}
        else:
            self.token_scopes = set()

    def __safe_get(self, obj: Bearer | dict[str, Any] | str | None) -> str | None:
        if isinstance(obj, Bearer):
            return obj.Bearer

        if isinstance(obj, dict):
            return obj.get("Bearer") or obj.get("bearer")

        if isinstance(obj, str):
            return obj

        return None
