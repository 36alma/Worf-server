"""Az értesítéstípusok katalógusa: a `BaseNotifier` alosztályok osztályattribútumaiból épül fel.

Ez a whitelist a felhasználói beállításokhoz (csak katalógusbeli, beállítható típusra és a típus által
támogatott csatornára írható kivétel), és ezt kapja meg a frontend a beállítás-képernyőhöz."""
from dataclasses import dataclass
from typing import cast

from conf.notifiers.structures import MessageOfType
from conf.notifiers.structures.base import BaseNotifier
from models.notification.notification_channel_enum import NotificationChannel

CATEGORY_ORDER: tuple[str, ...] = ("EVENT", "TASK", "MINUTES", "POST", "GROUP", "AUTH", "SYSTEM")


@dataclass(frozen=True)
class NotificationTypeInfo:
    notification_type: str
    category: str
    label: str
    channels: tuple[NotificationChannel, ...]
    configurable: bool
    required_group_permission: str | None
    action_kind: str | None
    members_only: bool = False


def _channels(cls: type[BaseNotifier]) -> tuple[NotificationChannel, ...]:
    enabled = (
        (NotificationChannel.MAIL, cls.mail_mode),
        (NotificationChannel.PUSH, cls.push_mode),
        (NotificationChannel.TELEGRAM, cls.telegram_mode),
        (NotificationChannel.INBOX, cls.inbox_mode),
    )
    return tuple(channel for channel, on in enabled if on)


def _info(cls: type[BaseNotifier]) -> NotificationTypeInfo:
    return NotificationTypeInfo(
        notification_type=cls.Type,
        category=cls.category,
        label=cls.mail_subject or cls.description or cls.Type,
        channels=_channels(cls),
        configurable=cls.user_configurable,
        required_group_permission=cls.required_group_permission,
        action_kind=cls.action_kind,
        members_only=cls.members_only,
    )


NOTIFICATION_CATALOG: dict[str, NotificationTypeInfo] = {
    cls.Type: _info(cls) for cls in cast(list[type[BaseNotifier]], MessageOfType)
}


def GetNotificationTypeInfo(notification_type: str) -> NotificationTypeInfo | None:
    return NOTIFICATION_CATALOG.get(notification_type)


def ListNotificationTypes() -> list[NotificationTypeInfo]:
    """A katalógus kategória, majd megjelenítési név szerint rendezve."""
    def sort_key(info: NotificationTypeInfo) -> tuple[int, str]:
        category_rank = CATEGORY_ORDER.index(info.category) if info.category in CATEGORY_ORDER else len(CATEGORY_ORDER)
        return (category_rank, info.label)
    return sorted(NOTIFICATION_CATALOG.values(), key=sort_key)
