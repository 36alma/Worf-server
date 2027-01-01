from services.audit import context as audit_context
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
from dataclasses import dataclass, field


@dataclass
class _PermissionContext:
    """Egyetlen kérés jogosultság-ellenőrzési állapota (sosem osztott a kérések között)."""
    ip: str = "Unknown"
    bearer: str = ""
    jti: str | None = None
    user_id: UUID | None = None
    user_role_id: UUID | None = None
    permission_id: UUID | None = None
    # OAuth 2.1 scope-enforcement: az OAuth-kliens által kiadott token (van `client_id`
    # claim) csak a benne engedélyezett scope-okra jogosít; a natív first-party token
    # (nincs `client_id`) marad tisztán role-alapú (dual-stack kompatibilitás).
    token_scopes: set[str] = field(default_factory=lambda: set[str]())
    enforce_scope: bool = False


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
        # SECURITY: a dekorátor-példány végpontonként egyetlen, a threadpoolban párhuzamosan futó
        # kérések között megosztott objektum, ezért a `self`-en csak az immutábilis konfiguráció
        # maradhat; minden kérésenkénti állapot a wrapperben létrehozott `_PermissionContext`-be kerül.
        self.permission = permission

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            ctx = _PermissionContext()
            self.__get_parameters(ctx, kwargs)
            self.__get_user_id(ctx)
            self.__get_user_role_id(ctx)
            self.__get_permission_id(ctx)

            # SECURITY (OAuth 2.1): a token scope-jának is le kell fednie a kért jogosultságot
            # (AND a role-check mellé), különben a token nem elég jogosult (insufficient_scope,
            # RFC 6750 §3.1 — 403 + WWW-Authenticate error="insufficient_scope").
            if not self.__check_scope(ctx):
                raise InsufficientScopeError(
                    ip=ctx.ip, permission=self.permission,
                    extra={"permission": self.permission, "jti": str(ctx.jti)},
                    message="Insufficient scope for the requested permission.")

            if self.__check_permission(ctx):
                return func(*args, **kwargs)

            raise PermissionDeniedError(
                ip=ctx.ip, extra={"permission": self.permission, "jti": str(ctx.jti)},
                message="Permission denied.")
        return wrapper

    def __check_scope(self, ctx: "_PermissionContext") -> bool:
        # Natív first-party token (nincs OAuth `client_id`): csak a role-check dönt.
        if not ctx.enforce_scope:
            return True
        return self.permission in ctx.token_scopes

    def __check_permission(self, ctx: "_PermissionContext") -> bool:
        with SessionLocal() as db:
            role_permission = db.query(role_permission_model.RolePermission).filter(
                role_permission_model.RolePermission.permission_id == ctx.permission_id,
                role_permission_model.RolePermission.role_id == ctx.user_role_id
            ).first()
            return role_permission is not None

    def __get_user_id(self, ctx: "_PermissionContext") -> None:
        payload = JWTTokenDecoded(ctx.ip, token=ctx.bearer)
        if not payload:
            raise AuthenticationError(
                message="A JWT token hiányzik vagy érvénytelen.",
                extra={},
                ip=ctx.ip
            )
        self.__extract_scopes(ctx, payload)
        AccessTokenCheck(ip=ctx.ip, access_token=ctx.bearer)()  # SECURITY FIX: VULN-001
        ctx.jti = AccessTokenJTI(ctx.ip, ctx.bearer)
        if ctx.jti is not None:
            user_id = GetUserIdFromJti(ctx.ip, ctx.jti)()
            if isinstance(user_id, UUID):
                ctx.user_id = user_id
                audit_context.set_actor(user_id, payload.get("client_id"))
            else:
                raise AppError(
                    message="Nem sikerült a felhasználói azonosítót kinyerni a JTI-ből.",
                    extra={"jti": str(ctx.jti)}, ip=ctx.ip)

        else:
            raise AppError(ip=ctx.ip, extra={}, message="A JTI nem nyerhető ki a tokenből.")

    def __get_user_role_id(self, ctx: "_PermissionContext") -> None:
        if isinstance(ctx.user_id, UUID):
            ctx.user_role_id = GetUserRoleID(ip=ctx.ip, user_id=ctx.user_id)
        else:
            raise AppError(
                ip=ctx.ip,
                extra={"user_id": str(ctx.user_id), "jti": str(ctx.jti)},
                message="Nem sikerült a felhasználói szerepkört kinyerni."
            )

    def __get_permission_id(self, ctx: "_PermissionContext") -> None:
        with SessionLocal() as Session:
            db_permission = Session.query(permission_model.Permission).filter(
                permission_model.Permission.name == self.permission).first()
            if db_permission:
                ctx.permission_id = db_permission.id
            else:
                raise RecordNotFoundError(
                    ip=ctx.ip,
                    extra={"permission": self.permission, "jti": str(ctx.jti)},
                    message="A kért jogosultság nem található."
                )

    def __get_parameters(self, ctx: "_PermissionContext", kwargs: Any) -> None:
        request = kwargs.get("request")
        if not isinstance(request, Request):
            raise AppError(
                ip=ctx.ip,
                extra={},
                message="A 'request' objektum nem található az végpont argumentumai között.")

        ctx.ip = self.__ip_check(request)

        user_bearer_data = kwargs.get("user")
        # Először a JSON-body Bearer mező (natív kliensek), majd fallback az
        # Authorization: Bearer headerre (OAuth 2.1 / MCP kliensek).
        bearer = self.__safe_get(user_bearer_data) or self.__bearer_from_header(request)
        if not bearer:
            raise AuthenticationError(ip=ctx.ip, extra={}, message="A Bearer token nem található.")

        ctx.bearer = bearer

    def __bearer_from_header(self, request: Request) -> str | None:
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            return header[7:].strip() or None
        return None

    def __ip_check(self, request: Request) -> str:
        ip = get_client_ip(request)  # SECURITY FIX: VULN-008
        if ip:
            return ip

        raise AuthenticationError(ip="Not Found", extra={}, message="Az IP cím nem található a requestben.")

    def __extract_scopes(self, ctx: "_PermissionContext", payload: dict[str, Any]) -> None:
        # OAuth-token ismérve: a `client_id` claim jelenléte. Ilyenkor a `scope` claim
        # (space-elválasztott) korlátozza a jogosultságokat; hiánya = üres scope-halmaz.
        ctx.enforce_scope = payload.get("client_id") is not None
        scope_claim = payload.get("scope")
        if isinstance(scope_claim, str):
            ctx.token_scopes = {s for s in scope_claim.split() if s}
        else:
            ctx.token_scopes = set()

    def __safe_get(self, obj: Bearer | dict[str, Any] | str | None) -> str | None:
        if isinstance(obj, Bearer):
            return obj.Bearer

        if isinstance(obj, dict):
            return obj.get("Bearer") or obj.get("bearer")

        if isinstance(obj, str):
            return obj

        return None
