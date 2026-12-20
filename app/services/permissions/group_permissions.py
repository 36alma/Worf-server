from functools import wraps
from typing import Any, Callable, cast
from uuid import UUID

from fastapi import Request

from core import AppError, AuthenticationError, PermissionDeniedError, RecordNotFoundError
from db.session import SessionLocal
from models import (
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
)
from schemas.IN.bearer import Bearer
from services.auth.auth_utils import GetUserIdFromJti, JWTTokenDecoded
from services.auth.token.access import AccessTokenCheck, AccessTokenJTI
from services.group.utils.get import GroupID
from utils.ip import get_client_ip
from dataclasses import dataclass, field


@dataclass
class _GroupPermissionContext:
    """Egyetlen kérés csoportszintű jogosultság-ellenőrzési állapota (sosem osztott a kérések között)."""
    ip: str = "Unknown"
    bearer: str = ""
    user_id: UUID | None = None
    jti: str | None = None
    token_payload: dict[str, Any] = field(default_factory=lambda: dict[str, Any]())
    group_id: UUID | None = None
    group_role_id: UUID | None = None


class RequiredGroupPermissions:
    """
    Csoportszintű jogosultság-ellenőrző dekorátor FastAPI végpontokhoz.

    A dekorátor a végpont meghívása előtt automatikusan:
    1. beolvassa a Bearer tokent a `user` argumentumból,
    2. beolvassa a `group_id` mezőt és UUID-re konvertálja (titkosított group ID-t is kezel),
    3. a Bearer token alapján kinyeri a felhasználó azonosítóját,
    4. ellenőrzi, hogy a felhasználó tagja-e a csoportnak,
    5. feloldja a csoportszerepkör azonosítót (token claimből, opcionális fallbackkel),
    6. ellenőrzi, hogy a szerepkör rendelkezik-e a megadott csoportjogosultsággal.

    Tipikus használat:
        @RequiredGroupPermissions("group.members.read")
        def endpoint(request: Request, group_id: str, user: dict[str, str]):
            ...

    Cél:
    - egységes RBAC ellenőrzés csoportos végpontokon,
    - központi hibaüzenetek és konzisztens ellenőrzési folyamat.
    """

    def __init__(
        self,
        group_permission: str,
        *, group_role_id_arg: str | None = None,
    ) -> None:
        """
        Inicializálja a dekorátort a szükséges csoportjogosultsággal.

        Args:
            group_permission (str): Elvárt csoportjogosultság neve
                (pl. `group.members.read`).
            group_role_id_arg (str | None, optional): Opcionális fallback kulcs,
                ha a csoportszerepkör-azonosító nem található token claimben.
                Alapértelmezett: `None`.
        """
        # SECURITY: a dekorátor-példány végpontonként megosztott a párhuzamos kérések között,
        # ezért itt csak immutábilis konfiguráció lehet; a kérésállapot a `_GroupPermissionContext`-ben él.
        self.group_permission = group_permission
        self.group_role_id_arg = group_role_id_arg

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        """
        Dekorál egy végpontfüggvényt csoporttagság- és jogosultság-ellenőrzéssel.

        A visszaadott wrapper csak akkor hívja meg az eredeti függvényt, ha minden
        ellenőrzés sikeres (token, `group_id`, tagság, szerepkör, jogosultság).

        Args:
            func (Callable[..., Any]): A dekorálandó végpontfüggvény. Kötelező.

        Returns:
            Callable[..., Any]: A jogosultságellenőrzéssel körbevett függvény.

        Raises:
            AppError: Hiányzó/hibás input (`request`, `group_id`) vagy fel nem oldható
                csoportszerepkör esetén.
            AuthenticationError: Érvénytelen vagy hiányzó hitelesítési adatok esetén.
            PermissionDeniedError: Ha a felhasználó nem csoporttag, vagy nincs megfelelő
                jogosultsága.
            RecordNotFoundError: Ha a szerepkör nem található a megadott csoportban.

        Example:
            >>> @RequiredGroupPermissions(
            ...     group_permission="group.members.read"
            ... )
            ... def list_members(request: Request, group_id: str, user: dict[str, str]):
            ...     return {"ok": True}
            >>> # Sikeres ellenőrzés után fut csak az endpoint.
        """
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            ctx = _GroupPermissionContext()
            self.__get_parameters(ctx, kwargs)
            self.__get_user_context_from_bearer(ctx)
            self.__ensure_user_member_of_group(ctx)
            self.__resolve_group_role_id(ctx, kwargs)
            self.__ensure_group_role_exists(ctx)

            if self.__check_permission(ctx):
                return func(*args, **kwargs)

            raise PermissionDeniedError(
                ip=ctx.ip,
                extra={"group_permission": self.group_permission, "group_id": str(ctx.group_id), "group_role_id": str(ctx.group_role_id)},
                message="A csoportszerepkör nem rendelkezik ezzel a jogosultsággal.",
            )

        return wrapper

    def __get_parameters(self, ctx: "_GroupPermissionContext", kwargs: dict[str, Any]) -> None:
        request = kwargs.get("request")
        if not isinstance(request, Request):
            raise AppError(
                ip=ctx.ip,
                extra={},
                message="A 'request' objektum nem található az végpont argumentumai között.",
            )

        ctx.ip = self.__ip_check(request)

        user_bearer_data = kwargs.get("user")
        bearer = self.__safe_get(user_bearer_data)
        if not bearer:
            raise AuthenticationError(ip=ctx.ip, extra={}, message="A Bearer token nem található.")
        ctx.bearer = bearer

        group_id_raw = kwargs.get("group_id")
        body = kwargs.get("user")
        if body is not None and group_id_raw is None:
            group_id_raw = self.__safe_attr(body, "group_id")

        ctx.group_id = self.__to_group_uuid(ctx, group_id_raw, "group_id")

    def __get_user_context_from_bearer(self, ctx: "_GroupPermissionContext") -> None:
        payload = JWTTokenDecoded(ctx.ip, token=ctx.bearer)
        if not isinstance(payload, dict):
            raise AuthenticationError(
                ip=ctx.ip,
                extra={},
                message="A JWT token hiányzik vagy érvénytelen.",
            )
        AccessTokenCheck(ip=ctx.ip, access_token=ctx.bearer)()  # SECURITY FIX: VULN-001
        ctx.token_payload = payload
        jti = AccessTokenJTI(ctx.ip, ctx.bearer)
        ctx.jti = jti
        user_id = GetUserIdFromJti(ctx.ip, jti)()
        if isinstance(user_id, UUID):
            ctx.user_id = user_id
            return
        raise AppError(
            ip=ctx.ip,
            extra={"jti": str(ctx.jti)},
            message="Nem sikerült user_id-t kinyerni a tokenből.",
        )

    def __ensure_user_member_of_group(self, ctx: "_GroupPermissionContext") -> None:
        with SessionLocal() as db:
            db_member = (
                db.query(group_members_models.GroupMembers)
                .filter(
                    group_members_models.GroupMembers.group_id == ctx.group_id,
                    group_members_models.GroupMembers.user_id == ctx.user_id,
                )
                .first()
            )
            if db_member is None:
                raise PermissionDeniedError(
                    ip=ctx.ip,
                    extra={"group_id": str(ctx.group_id), "user_id": str(ctx.user_id), "jti": str(ctx.jti)},
                    message="A felhasználó nem tagja a megadott csoportnak.",
                )

    def __resolve_group_role_id(self, ctx: "_GroupPermissionContext", kwargs: dict[str, Any]) -> None:
        group_key = str(ctx.group_id) if isinstance(ctx.group_id, UUID) else ""
        claim_value = ctx.token_payload.get("group_role_id")
        if claim_value is not None:
            ctx.group_role_id = self.__to_uuid(ctx, claim_value, "group_role_id")
            return

        group_roles_raw = ctx.token_payload.get("group_roles")
        if isinstance(group_roles_raw, dict):
            group_roles = cast(dict[str, Any], group_roles_raw)
            mapped = group_roles.get(group_key)
            if mapped is not None:
                ctx.group_role_id = self.__to_uuid(ctx, mapped, f"group_roles['{group_key}']")
                return

        if self.group_role_id_arg:
            group_role_id_raw = kwargs.get(self.group_role_id_arg)
            body = kwargs.get("user")
            if body is not None and group_role_id_raw is None:
                group_role_id_raw = self.__safe_attr(body, self.group_role_id_arg)
            if group_role_id_raw is not None:
                ctx.group_role_id = self.__to_uuid(ctx, group_role_id_raw, self.group_role_id_arg)
                return

        # Fallback: szerepkor feloldasa a tagsag rekordbol.
        with SessionLocal() as db:
            db_member = (
                db.query(group_members_models.GroupMembers.group_role_id)
                .filter(
                    group_members_models.GroupMembers.group_id == ctx.group_id,
                    group_members_models.GroupMembers.user_id == ctx.user_id,
                )
                .first()
            )
            if db_member is not None and db_member.group_role_id is not None:
                ctx.group_role_id = db_member.group_role_id
                return

        # Hiányzó claim/fallback esetén ne dobjunk külön hibát:
        # a jogosultságellenőrzés `None` szerepkörrel fog sikertelen lenni.
        ctx.group_role_id = None

    def __ensure_group_role_exists(self, ctx: "_GroupPermissionContext") -> None:
        if ctx.group_role_id is None:
            return

        with SessionLocal() as db:
            db_group_role = (
                db.query(group_roles_model.GroupRoles)
                .filter(
                    group_roles_model.GroupRoles.id == ctx.group_role_id,
                    group_roles_model.GroupRoles.group_id == ctx.group_id
                )
                .first()
            )

            if db_group_role is None:
                raise RecordNotFoundError(
                    ip=ctx.ip,
                    extra={"group_id": str(ctx.group_id), "group_role_id": str(ctx.group_role_id)},
                    message="A megadott csoportszerepkör nem található a csoportban.",
                )

    def __check_permission(self, ctx: "_GroupPermissionContext") -> bool:
        if ctx.group_role_id is None:
            return False

        with SessionLocal() as db:
            db_role_permission_link = (
                db.query(group_role_permission_model.GroupRolePermission)
                .join(
                    group_permissions_model.GroupPermissions,
                    group_permissions_model.GroupPermissions.id
                    == group_role_permission_model.GroupRolePermission.group_permission_id,
                )
                .filter(
                    group_role_permission_model.GroupRolePermission.group_role_id == ctx.group_role_id,
                    group_permissions_model.GroupPermissions.name == self.group_permission,
                )
                .first()
            )
            return db_role_permission_link is not None

    def __ip_check(self, request: Request) -> str:
        ip = get_client_ip(request)  # SECURITY FIX: VULN-008
        if ip:
            return ip

        raise AuthenticationError(ip="Not Found", extra={}, message="Az IP cím nem található a requestben.")

    def __safe_attr(self, obj: Any, key: str) -> Any:
        if isinstance(obj, dict):
            values = cast(dict[str, Any], obj)
            return values.get(key)
        return getattr(obj, key, None)

    def __safe_get(self, obj: Bearer | dict[str, Any] | str | None) -> str | None:
        if isinstance(obj, Bearer):
            return obj.Bearer
        if isinstance(obj, dict):
            return obj.get("Bearer") or obj.get("bearer")
        if isinstance(obj, str):
            return obj
        return None

    def __to_group_uuid(self, ctx: "_GroupPermissionContext", value: Any, field_name: str) -> UUID:
        if isinstance(value, UUID):
            return value

        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned:
                try:
                    return GroupID().decode(cleaned)
                except Exception:
                    return self.__to_uuid(ctx, cleaned, field_name)

        raise AppError(
            ip=ctx.ip,
            extra={"field": field_name},
            message="A mező kötelező és titkosított group_id vagy UUID típusúnak kell lennie.",
        )

    def __to_uuid(self, ctx: "_GroupPermissionContext", value: Any, field_name: str) -> UUID:
        if isinstance(value, UUID):
            return value

        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned:
                try:
                    return UUID(cleaned)
                except ValueError as exc:
                    raise AppError(
                        ip=ctx.ip,
                        extra={"field": field_name, "value": str(value)},
                        message="A mező nem érvényes UUID.",
                    ) from exc

        raise AppError(
            ip=ctx.ip,
            extra={"field": field_name},
            message="A mező kötelező és UUID típusúnak kell lennie.",
        )
