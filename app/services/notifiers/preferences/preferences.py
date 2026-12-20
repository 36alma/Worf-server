"""Értesítési beállítások: kivétel-alapú leiratkozás.

Alapból minden értesítés minden csatornán be van kapcsolva; csak a letiltásokat (kivételeket) tároljuk a
`notification_opt_outs` táblában. A módosítás a katalógus whitelistje alapján validál: csak létező, beállítható
típusra és a típus által támogatott csatornára írható kivétel, csoportra pedig csak akkor, ha a hívó a csoport
tagja (így nem lehet idegen csoportokra szemétsorokat írni, sem csoportazonosítókat próbálgatni)."""
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from conf.notifiers.catalog import GetNotificationTypeInfo, ListNotificationTypes
from core import BusinessRuleError, DatabaseError, ValidationError, logger
from db.session import SessionLocal
from models import NotificationChannel, NotificationOptOut, group_members_models
from schemas.IN.notification import NotificationPreferenceChange
from services.group.utils.get.group_id import GroupID
from services.permissions.group_scope import GroupNamesByID

MAX_OPT_OUTS_PER_USER = 1000


@dataclass(frozen=True)
class _Change:
    notification_type: str
    channel: NotificationChannel
    group_id: UUID | None
    enabled: bool


def _decode_group_id(ip: str, raw_value: str) -> UUID:
    try:
        return GroupID().decode(raw_value.strip())
    except Exception:
        raise ValidationError(ip=ip, extra={}, message="A group_id mező nem érvényes csoport azonosító.")


def _member_group_ids(Session: OrmSession, user_id: UUID) -> set[UUID]:
    return set(Session.execute(
        select(group_members_models.GroupMembers.group_id).where(
            group_members_models.GroupMembers.user_id == user_id)
    ).scalars().all())


def _validate(ip: str, change: NotificationPreferenceChange) -> _Change:
    info = GetNotificationTypeInfo(change.notification_type)
    if info is None or not info.configurable:
        raise ValidationError(
            ip=ip, extra={"notification_type": change.notification_type},
            message="Nem beállítható értesítéstípus.",
            client_message="Nem beállítható értesítéstípus.")
    channel = NotificationChannel[change.channel]
    if channel not in info.channels:
        raise ValidationError(
            ip=ip, extra={"notification_type": change.notification_type, "channel": change.channel},
            message="A típus nem támogatja a csatornát.",
            client_message="A típus nem támogatja ezt a csatornát.")
    group_id = _decode_group_id(ip, change.group_id) if change.group_id else None
    return _Change(change.notification_type, channel, group_id, change.enabled)


def _opt_out_filter(user_id: UUID, change: _Change) -> list[Any]:
    group_clause = (NotificationOptOut.group_id.is_(None) if change.group_id is None
                    else NotificationOptOut.group_id == change.group_id)
    return [
        NotificationOptOut.user_id == user_id,
        NotificationOptOut.notification_type == change.notification_type,
        NotificationOptOut.channel == change.channel,
        group_clause,
    ]


def _apply(Session: OrmSession, user_id: UUID, change: _Change) -> None:
    conditions = _opt_out_filter(user_id, change)
    if change.enabled:
        Session.execute(delete(NotificationOptOut).where(*conditions))
        return
    exists = Session.execute(select(NotificationOptOut.id).where(*conditions)).first()
    if exists is None:
        Session.add(NotificationOptOut(
            user_id=user_id, notification_type=change.notification_type,
            channel=change.channel, group_id=change.group_id))


def GetNotificationPreferences(ip: str, user_id: UUID) -> dict[str, Any]:
    """A beállítható típusok katalógusa és a felhasználó kivételei (csak a jelenlegi csoportjaira)."""
    types = [
        {
            "notification_type": info.notification_type,
            "category": info.category,
            "label": info.label,
            "channels": [channel.name for channel in info.channels],
            "configurable": info.configurable,
        }
        for info in ListNotificationTypes()
    ]
    try:
        with SessionLocal() as Session:
            member_groups = _member_group_ids(Session, user_id)
            rows = Session.query(NotificationOptOut).filter(
                NotificationOptOut.user_id == user_id).order_by(NotificationOptOut.created_at).all()
            opt_outs = [
                (row.notification_type, row.channel, row.group_id) for row in rows
                if GetNotificationTypeInfo(row.notification_type) is not None
                and (row.group_id is None or row.group_id in member_groups)
            ]
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                            message="Értesítési beállítások lekérdezése sikertelen.")
    group_names = GroupNamesByID(ip, {group_id for _, _, group_id in opt_outs if group_id is not None})
    return {
        "types": types,
        "opt_outs": [
            {
                "notification_type": notification_type,
                "channel": channel.name,
                "group_id": GroupID().encode(group_id) if group_id is not None else None,
                "group_name": group_names.get(group_id) if group_id is not None else None,
            }
            for notification_type, channel, group_id in opt_outs
        ],
    }


def SetNotificationPreferences(
        ip: str, user_id: UUID, changes: list[NotificationPreferenceChange]) -> dict[str, Any]:
    """Kivételek tömeges be/kikapcsolása egyetlen tranzakcióban (mind vagy egyik sem). Idempotens."""
    validated = list({
        (change.notification_type, change.channel, change.group_id): change
        for change in (_validate(ip, raw) for raw in changes)
    }.values())
    try:
        with SessionLocal() as Session:
            with Session.begin():
                wanted_groups = {change.group_id for change in validated if change.group_id is not None}
                if not wanted_groups <= _member_group_ids(Session, user_id):
                    # Nem létező és nem saját csoport ugyanazt a választ kapja (nincs felsorolás).
                    raise ValidationError(ip=ip, extra={"user_id": str(user_id)}, message=(
                        "Kivétel csak olyan csoportra állítható, amelynek a hívó a tagja."),
                        client_message="A group_id mező nem érvényes csoport azonosító.")
                for change in validated:
                    _apply(Session, user_id, change)
                Session.flush()
                total = Session.execute(select(func.count(NotificationOptOut.id)).where(
                    NotificationOptOut.user_id == user_id)).scalar_one()
                if total > MAX_OPT_OUTS_PER_USER:
                    raise BusinessRuleError(
                        ip=ip, extra={"total": total, "user_id": str(user_id)}, message="Túl sok értesítési kivétel.",
                        client_message=f"Legfeljebb {MAX_OPT_OUTS_PER_USER} értesítési kivétel állítható be.")
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                            message="Értesítési beállítások mentése sikertelen.")
    logger.info(ip, {"changed_count": len(validated), "user_id": str(user_id)}, "Értesítési beállítások módosítva.")
    return GetNotificationPreferences(ip, user_id)


def ResetNotificationPreferences(ip: str, user_id: UUID, group_id: str | None = None) -> dict[str, Any]:
    """Minden kivétel törlése (minden értesítés újra bekapcsol), vagy csak az adott csoportra vonatkozóké."""
    conditions: list[Any] = [NotificationOptOut.user_id == user_id]
    if group_id:
        conditions.append(NotificationOptOut.group_id == _decode_group_id(ip, group_id))
    try:
        with SessionLocal() as Session:
            with Session.begin():
                Session.execute(delete(NotificationOptOut).where(*conditions))
    except SQLAlchemyError as exc:
        raise DatabaseError(ip=ip, extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                            message="Értesítési beállítások visszaállítása sikertelen.")
    logger.info(ip, {"group_scoped": bool(group_id), "user_id": str(user_id)}, "Értesítési kivételek visszaállítva.")
    return GetNotificationPreferences(ip, user_id)
