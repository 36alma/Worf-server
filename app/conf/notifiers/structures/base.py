from typing import Any, cast, Optional
from uuid import UUID
from core import config, logger
import datetime


class NotifierMeta(type):
    def __init__(cls, name: str, bases: tuple[type[Any], ...], attrs: dict[str, Any]) -> None:
        annotations: dict[str, type[Any]] = {}

        def merge_annotations(source: object) -> None:
            if not isinstance(source, dict):
                return
            typed_source = cast(dict[str, object], source)
            for key, value in typed_source.items():
                if isinstance(value, type):
                    annotations[key] = value

        # Összegyűjtjük a type hint-eket (pl. Type: str)
        for base in bases:
            merge_annotations(getattr(base, "__annotations__", {}))
        merge_annotations(attrs.get("__annotations__", {}))

        # Típusellenőrzés a gyerekosztály változói alapján
        for key, expected_type in annotations.items():
            if key in attrs:  # ha a gyerek osztály megadta az értéket
                value = attrs[key]
                if not isinstance(value, expected_type):
                    raise TypeError(
                        f"{name}.{key} nem {expected_type.__name__}, hanem {type(value).__name__}"
                    )

        super().__init__(name, bases, attrs)


class BaseNotifier(metaclass=NotifierMeta):
    Type: str
    Broadcast_notification: bool = False
    telegram_mode: bool
    telegram_template_root: Optional[str] = None
    telegram_template_file: Optional[str] = None
    mail_mode: bool
    mail_template_root: Optional[str] = None
    mail_template_file: Optional[str] = None
    mail_subject: Optional[str] = None
    push_mode: bool
    push_template_root: Optional[str] = None
    push_template_file: Optional[str] = None
    description: Optional[str] = None

    def __init__(self, receiver_user_id: UUID | list[UUID], send_at: float = datetime.datetime.now(
            config.Timezone_OBJ).timestamp()) -> None:
        """
        receiver_user_id: egy vagy több címzett azonosítója.
        send_at: ütemezett küldési idő (UNIX timestamp).
        data: init után készülő snapshot az aktuális példány mezőiről, sablon/serialize célra.
        """
        self.receiver_user_id: UUID | list[UUID] = receiver_user_id
        self.send_at: float = send_at
        self.support_email = config.SUPPORT_MAIL
        self.app_name = config.APP_NAME
        self.domain = config.DOMAIN
        if not hasattr(self, "date"):
            self.date = datetime.datetime.now(config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")
        self.data = vars(self).copy()
        try:
            self.data.pop("data")
        except KeyError as e:
            logger.debug(False, e=e)
            pass
