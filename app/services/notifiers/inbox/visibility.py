"""Melyik inbox-elemet láthatja a címzett MOST.

Egy elem tartalma egy csoport adatairól szól (esemény neve, task címe...), ezért csak akkor adjuk ki, ha a
címzett most is a csoport aktív tagja, és rendelkezik a típus olvasási jogával. Aki kikerül a csoportból vagy
elveszti a jogot, annak a korábbi elemei is eltűnnek. A szűrés teljesen SQL-ben történik (a lapozás pontos marad),
az ismeretlen (katalógusban nem szereplő) típusok elemei rejtve maradnak (fail-closed)."""
from uuid import UUID

from sqlalchemy import ColumnElement, and_, false, or_

from conf.notifiers.catalog import NOTIFICATION_CATALOG
from models import NotificationInboxItem
from services.permissions.group_scope import GroupIdsWithPermissions


def _types_by_permission() -> tuple[list[str], dict[str, list[str]]]:
    free_types: list[str] = []
    by_permission: dict[str, list[str]] = {}
    for info in NOTIFICATION_CATALOG.values():
        if info.required_group_permission is None:
            free_types.append(info.notification_type)
        else:
            by_permission.setdefault(info.required_group_permission, []).append(info.notification_type)
    return free_types, by_permission


def VisibleInboxClause(user_id: UUID) -> ColumnElement[bool]:
    free_types, by_permission = _types_by_permission()
    clauses: list[ColumnElement[bool]] = []
    if free_types:
        clauses.append(NotificationInboxItem.notification_type.in_(free_types))
    for permission, types in by_permission.items():
        clauses.append(and_(
            NotificationInboxItem.notification_type.in_(types),
            NotificationInboxItem.group_id.in_(GroupIdsWithPermissions(user_id, [permission])),
        ))
    return or_(*clauses) if clauses else false()
