"""Jegyzőkönyvvezető és hitelesítő (WITNESS) alkalmassági szabályok - egyetlen helyen.

Minden belépési pont (REST route, MCP tool, import) a service rétegen keresztül
ezeket hívja, így a szabály nem kerülhető meg egy másik útvonallal.

Az alkalmasság a DB-beli csoporttagságból és a tag szerepkörének jogosultságaiból
számolódik (nem a JWT claimből), ezért egy frissen szerepkört váltott felhasználónál
a lista és a tényleges (claim-alapú) route-ellenőrzés átmenetileg eltérhet, amíg a
felhasználó tokenje meg nem újul.
"""
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Query
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import (
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    user_model,
)
from services.minutes.utils.error_codes import MinutesErrorCode

# A jegyzőkönyvvezető szerkeszti a tartalmat.
MINUTE_TAKER_PERMISSIONS: tuple[str, ...] = ("group.minutes.modify",)
# A hitelesítőnek látnia kell a jegyzőkönyvet ÉS szavaznia kell rajta: csak olvasási
# joggal felvehető lenne, de nem tudna szavazni, és a jegyzőkönyv soha nem lenne APPROVED.
WITNESS_PERMISSIONS: tuple[str, ...] = ("group.minutes.read", "group.minutes.approve")

_CANDIDATE_LIMIT_CAP = 50


def _membership_permission_query(
    session: OrmSession, group_id: UUID, permissions: tuple[str, ...],
) -> Query[Any]:
    """Aktív csoporttagok, akiknek a szerepköre MINDEN kért jogosultságot tartalmazza."""
    return (
        session.query(user_model.User.id, user_model.User.username, user_model.User.full_name)
        .join(group_members_models.GroupMembers, group_members_models.GroupMembers.user_id == user_model.User.id)
        .join(
            group_role_permission_model.GroupRolePermission,
            group_role_permission_model.GroupRolePermission.group_role_id
            == group_members_models.GroupMembers.group_role_id,
        )
        .join(
            group_permissions_model.GroupPermissions,
            group_permissions_model.GroupPermissions.id
            == group_role_permission_model.GroupRolePermission.group_permission_id,
        )
        .filter(
            group_members_models.GroupMembers.group_id == group_id,
            user_model.User.is_active.is_(True),
            group_permissions_model.GroupPermissions.name.in_(permissions),
        )
        .group_by(user_model.User.id, user_model.User.username, user_model.User.full_name)
        .having(func.count(func.distinct(group_permissions_model.GroupPermissions.name)) == len(set(permissions)))
    )


def UserHasGroupPermissions(ip: str, group_id: UUID, user_id: UUID, permissions: Iterable[str]) -> bool:
    """Igaz, ha a felhasználó aktív tagja a csoportnak, és a szerepköre minden kért jogosultságot tartalmaz."""
    required = tuple(dict.fromkeys(permissions))
    try:
        with SessionLocal() as Session:
            query = _membership_permission_query(Session, group_id, required).filter(
                user_model.User.id == user_id)
            return query.first() is not None
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a jogosultság-ellenőrzéskor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "user_id": str(user_id), "error_message": str(exc)})


def EnsureMinuteTakerEligible(ip: str, group_id: UUID, user_id: UUID | None) -> None:
    if user_id is None:
        raise ValidationError(
            ip=ip,
            message="A jegyzőkönyvvezető (minute_taker_id) megadása kötelező.",
            extra={},
            client_message=MinutesErrorCode.MINUTE_TAKER_REQUIRED,
        )
    if not UserHasGroupPermissions(
        ip=ip, group_id=group_id, user_id=user_id, permissions=MINUTE_TAKER_PERMISSIONS,
    ):
        raise ValidationError(
            ip=ip,
            message=(
                "A jegyzőkönyvvezető nem aktív csoporttag, "
                f"vagy a szerepköre nem rendelkezik ezzel: {', '.join(MINUTE_TAKER_PERMISSIONS)}."
            ),
            extra={"group_id": str(group_id), "user_id": str(user_id)},
            client_message=MinutesErrorCode.MINUTE_TAKER_NOT_ELIGIBLE,
        )


def EnsureWitnessEligible(
    ip: str, group_id: UUID, user_id: UUID | None, minute_taker_id: UUID | None,
) -> None:
    if user_id is None:
        raise ValidationError(
            ip=ip,
            message="Hitelesítő (WITNESS) csak regisztrált csoporttag lehet, külsős (display_name) nem.",
            extra={},
            client_message=MinutesErrorCode.WITNESS_REQUIRES_USER,
        )
    if minute_taker_id is not None and user_id == minute_taker_id:
        raise ValidationError(
            ip=ip,
            message="A jegyzőkönyvvezető nem lehet egyben hitelesítő is.",
            extra={"user_id": str(user_id)},
            client_message=MinutesErrorCode.WITNESS_IS_MINUTE_TAKER,
        )
    if not UserHasGroupPermissions(ip=ip, group_id=group_id, user_id=user_id, permissions=WITNESS_PERMISSIONS):
        raise ValidationError(
            ip=ip,
            message=(
                "A hitelesítő nem aktív csoporttag, "
                f"vagy a szerepköre nem rendelkezik ezekkel: {', '.join(WITNESS_PERMISSIONS)}."
            ),
            extra={"group_id": str(group_id), "user_id": str(user_id)},
            client_message=MinutesErrorCode.WITNESS_NOT_ELIGIBLE,
        )


def EligibleUserIds(
    ip: str, group_id: UUID, user_ids: Iterable[UUID], permissions: Iterable[str],
) -> set[UUID]:
    """A megadott felhasználók közül azok, akik aktív csoporttagok, és a szerepkörük minden kért jogot tartalmaz.

    Batch: egyetlen lekérdezés N felhasználóra (a `UserHasGroupPermissions` egyesével kérdez)."""
    ids = set(user_ids)
    if not ids:
        return set()
    required = tuple(dict.fromkeys(permissions))
    try:
        with SessionLocal() as Session:
            rows = _membership_permission_query(Session, group_id, required).filter(
                user_model.User.id.in_(ids)).all()
            return {row.id for row in rows}
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a jogosultság-ellenőrzéskor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})


def ListEligibleMembers(
    ip: str, group_id: UUID, permissions: tuple[str, ...], query: str = "", limit: int = 20,
    exclude_user_ids: Iterable[UUID] = (),
) -> list[tuple[UUID, str, str | None]]:
    """A csoport azon aktív tagjai, akiknek a szerepköre minden kért jogot tartalmaz (név/felhasználónév szerint szűrhetően)."""
    capped_limit = max(1, min(limit, _CANDIDATE_LIMIT_CAP))
    cleaned = query.strip()
    excluded = set(exclude_user_ids)
    try:
        with SessionLocal() as Session:
            candidates = _membership_permission_query(Session, group_id, permissions)
            if cleaned:
                pattern = f"%{cleaned}%"
                candidates = candidates.filter(
                    or_(user_model.User.username.ilike(pattern), user_model.User.full_name.ilike(pattern)))
            if excluded:
                candidates = candidates.filter(user_model.User.id.not_in(excluded))
            rows = candidates.order_by(user_model.User.username).limit(capped_limit).all()
            return [(row.id, row.username, row.full_name) for row in rows]
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a jelöltek lekérdezésekor.", extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})


def ListWitnessCandidates(
    ip: str, group_id: UUID, query: str = "", limit: int = 20, exclude_user_id: UUID | None = None,
) -> list[tuple[UUID, str, str | None]]:
    """A hitelesítőnek felvehető tagok (`WITNESS_PERMISSIONS`)."""
    return ListEligibleMembers(
        ip=ip, group_id=group_id, permissions=WITNESS_PERMISSIONS, query=query, limit=limit,
        exclude_user_ids=(exclude_user_id,) if exclude_user_id is not None else ())


def ListMinuteTakerCandidates(
    ip: str, group_id: UUID, query: str = "", limit: int = 20, exclude_user_ids: Iterable[UUID] = (),
) -> list[tuple[UUID, str, str | None]]:
    """A jegyzőkönyvvezetőnek választható tagok (`MINUTE_TAKER_PERMISSIONS`)."""
    return ListEligibleMembers(
        ip=ip, group_id=group_id, permissions=MINUTE_TAKER_PERMISSIONS, query=query, limit=limit,
        exclude_user_ids=exclude_user_ids)
