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
from utils import get_client_ip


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
        *,group_role_id_arg: str | None = None,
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
        self.group_permission = group_permission
        self.group_role_id_arg = group_role_id_arg
        self.bearer: str = ""
        self.user_id: UUID | None = None
        self.jti: str | None = None
        self.token_payload: dict[str, Any] = {}
        self.ip: str = "Unknown"
        self.group_id: UUID | None = None
        self.group_role_id: UUID | None = None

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
        def wrapper(*args: Any, **kwargs: Any):
            self.__get_parameters(kwargs)
            self.__get_user_context_from_bearer()
            self.__ensure_user_member_of_group()
            self.__resolve_group_role_id(kwargs)
            self.__ensure_group_role_exists()

            if self.__check_permission():
                return func(*args, **kwargs)

            raise PermissionDeniedError(
                ip=self.ip,
                message=(
                    f"A csoportszerepkör nem rendelkezik ezzel a jogosultsággal: "
                    f"'{self.group_permission}'. "
                    f"(GROUP_ID:{self.group_id} GROUP_ROLE_ID:{self.group_role_id})"
                ),
            )

        return wrapper

    def __get_parameters(self, kwargs: dict[str, Any]) -> None:
        request = kwargs.get("request")
        if not isinstance(request, Request):
            raise AppError(
                ip=self.ip,
                message="A 'request' objektum nem található az végpont argumentumai között.",
            )

        self.ip = self.__ip_check(request)

        user_bearer_data = kwargs.get("user")
        bearer = self.__safe_get(user_bearer_data)
        if not bearer:
            raise AuthenticationError(ip=self.ip, message="A Bearer token nem található.")
        self.bearer = bearer

        group_id_raw = kwargs.get("group_id")
        body = kwargs.get("user")
        if body is not None and group_id_raw is None:
            group_id_raw = self.__safe_attr(body, "group_id")

        self.group_id = self.__to_group_uuid(group_id_raw, "group_id")

    def __get_user_context_from_bearer(self) -> None:
        payload = JWTTokenDecoded(self.ip, token=self.bearer)
        if not isinstance(payload, dict):
            raise AuthenticationError(
                ip=self.ip,
                message="A JWT token hiányzik vagy érvénytelen.",
            )
        AccessTokenCheck(ip=self.ip, access_token=self.bearer)()  # SECURITY FIX: VULN-001
        self.token_payload = cast(dict[str, Any], payload)
        jti = AccessTokenJTI(self.ip, self.bearer)
        self.jti = jti
        user_id = GetUserIdFromJti(self.ip, jti)()
        if isinstance(user_id, UUID):
            self.user_id = user_id
            return
        raise AppError(
            ip=self.ip,
            message=f"Nem sikerült user_id-t kinyerni a tokenből. (JTI:{self.jti})",
        )

    def __ensure_user_member_of_group(self) -> None:
        with SessionLocal() as db:
            db_member = (
                db.query(group_members_models.GroupMembers)
                .filter(
                    group_members_models.GroupMembers.group_id == self.group_id,
                    group_members_models.GroupMembers.user_id == self.user_id,
                )
                .first()
            )
            if db_member is None:
                raise PermissionDeniedError(
                    ip=self.ip,
                    message=(
                        "A felhasználó nem tagja a megadott csoportnak. "
                        f"(GROUP_ID:{self.group_id} USER_ID:{self.user_id} JTI:{self.jti})"
                    ),
                )

    def __resolve_group_role_id(self, kwargs: dict[str, Any]) -> None:
        group_key = str(self.group_id) if isinstance(self.group_id, UUID) else ""
        claim_value = self.token_payload.get("group_role_id")
        if claim_value is not None:
            self.group_role_id = self.__to_uuid(claim_value, "group_role_id")
            return

        group_roles_raw = self.token_payload.get("group_roles")
        if isinstance(group_roles_raw, dict):
            group_roles = cast(dict[str, Any], group_roles_raw)
            mapped = group_roles.get(group_key)
            if mapped is not None:
                self.group_role_id = self.__to_uuid(mapped, f"group_roles['{group_key}']")
                return

        if self.group_role_id_arg:
            group_role_id_raw = kwargs.get(self.group_role_id_arg)
            body = kwargs.get("user")
            if body is not None and group_role_id_raw is None:
                group_role_id_raw = self.__safe_attr(body, self.group_role_id_arg)
            if group_role_id_raw is not None:
                self.group_role_id = self.__to_uuid(group_role_id_raw, self.group_role_id_arg)
                return

        # Fallback: szerepkor feloldasa a tagsag rekordbol.
        with SessionLocal() as db:
            db_member = (
                db.query(group_members_models.GroupMembers.group_role_id)
                .filter(
                    group_members_models.GroupMembers.group_id == self.group_id,
                    group_members_models.GroupMembers.user_id == self.user_id,
                )
                .first()
            )
            if db_member is not None and db_member.group_role_id is not None:
                self.group_role_id = db_member.group_role_id
                return

        # Hiányzó claim/fallback esetén ne dobjunk külön hibát:
        # a jogosultságellenőrzés `None` szerepkörrel fog sikertelen lenni.
        self.group_role_id = None

    def __ensure_group_role_exists(self) -> None:
        if self.group_role_id is None:
            return

        with SessionLocal() as db:
            db_group_role = (
                db.query(group_roles_model.GroupRoles)
                .filter(
                    group_roles_model.GroupRoles.id == self.group_role_id,
                    group_roles_model.GroupRoles.group_id == self.group_id
                )
                .first()
            )

            if db_group_role is None:
                raise RecordNotFoundError(
                    ip=self.ip,
                    message=(
                        "A megadott csoportszerepkör nem található a csoportban. "
                        f"(GROUP_ID:{self.group_id} GROUP_ROLE_ID:{self.group_role_id})"
                    ),
                )

    def __check_permission(self) -> bool:
        if self.group_role_id is None:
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
                    group_role_permission_model.GroupRolePermission.group_role_id == self.group_role_id,
                    group_permissions_model.GroupPermissions.name == self.group_permission,
                )
                .first()
            )
            return db_role_permission_link is not None

    def __ip_check(self, request: Request) -> str:
        ip = get_client_ip(request)  # SECURITY FIX: VULN-008
        if ip:
            return ip

        raise AuthenticationError(ip="Not Found", message="Az IP cím nem található a requestben.")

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

    def __to_group_uuid(self, value: Any, field_name: str) -> UUID:
        if isinstance(value, UUID):
            return value

        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned:
                try:
                    return GroupID().decode(cleaned)
                except Exception:
                    return self.__to_uuid(cleaned, field_name)

        raise AppError(
            ip=self.ip,
            message=f"A(z) '{field_name}' kötelező és titkosított group_id vagy UUID típusúnak kell lennie.",
        )

    def __to_uuid(self, value: Any, field_name: str) -> UUID:
        if isinstance(value, UUID):
            return value

        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned:
                try:
                    return UUID(cleaned)
                except ValueError as exc:
                    raise AppError(
                        ip=self.ip,
                        message=f"A(z) '{field_name}' nem érvényes UUID: {value}",
                    ) from exc

        raise AppError(
            ip=self.ip,
            message=f"A(z) '{field_name}' kötelező és UUID típusúnak kell lennie.",
        )
