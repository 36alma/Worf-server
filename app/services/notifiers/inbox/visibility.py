"""Melyik inbox-elemet láthatja a címzett MOST.

Egy elem tartalma egy csoport adatairól szól (esemény neve, task címe...), ezért csak akkor adjuk ki, ha a
címzett most is a csoport aktív tagja, és rendelkezik a típus olvasási jogával (a `members_only` típusoknál a
tagság elég). Aki kikerül a csoportból vagy
elveszti a jogot, annak a korábbi elemei is eltűnnek. A szűrés teljesen SQL-ben történik (a lapozás pontos marad),
az ismeretlen (katalógusban nem szereplő) típusok elemei rejtve maradnak (fail-closed)."""
from uuid import UUID

from sqlalchemy import ColumnElement, and_, false, or_, select

from conf.notifiers.catalog import NOTIFICATION_CATALOG
from models import NotificationInboxItem, group_members_models
from services.permissions.group_scope import GroupIdsWithPermissions


def _types_by_permission() -> tuple[list[str], list[str], dict[str, list[str]]]:
    free_types: list[str] = []
    member_types: list[str] = []
    by_permission: dict[str, list[str]] = {}
    for info in NOTIFICATION_CATALOG.values():
        if info.required_group_permission is None:
            (member_types if info.members_only else free_types).append(info.notification_type)
        else:
            by_permission.setdefault(info.required_group_permission, []).append(info.notification_type)
    return free_types, member_types, by_permission


def VisibleInboxClause(user_id: UUID) -> ColumnElement[bool]:
    free_types, member_types, by_permission = _types_by_permission()
    clauses: list[ColumnElement[bool]] = []
    if free_types:
        clauses.append(NotificationInboxItem.notification_type.in_(free_types))
    if member_types:
        Members = group_members_models.GroupMembers
        clauses.append(and_(
            NotificationInboxItem.notification_type.in_(member_types),
            or_(
                NotificationInboxItem.group_id.is_(None),
                NotificationInboxItem.group_id.in_(select(Members.group_id).where(Members.user_id == user_id)),
            ),
        ))
    for permission, types in by_permission.items():
        clauses.append(and_(
            NotificationInboxItem.notification_type.in_(types),
            NotificationInboxItem.group_id.in_(GroupIdsWithPermissions(user_id, [permission])),
        ))
    return or_(*clauses) if clauses else false()
