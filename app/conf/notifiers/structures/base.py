from dataclasses import dataclass
from typing import Any, ClassVar, cast, Optional, Self
from uuid import UUID
from core import config, logger
import datetime


@dataclass(frozen=True)
class NotificationContext:
    """Az értesítés tárgya és kiváltója. Ez alapján szűr a kiküldés (csoporttagság, jogosultság, kivételek,
    a kiváltó felhasználó kihagyása), és ez kerül az inbox-elembe. Szándékosan NEM része a `data` sablon-
    kontextusnak, hogy a nyers belső azonosítók ne szivárogjanak a mail/push/Telegram sablonokba."""
    group_id: UUID | None = None
    entity_type: str | None = None
    entity_id: UUID | None = None
    actor_user_id: UUID | None = None
    dedupe_key: str | None = None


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
    # Értesítési beállítások és inbox:
    # - `category`: a beállítás-képernyő csoportosítása (EVENT / TASK / MINUTES / POST / GROUP / AUTH / SYSTEM).
    # - `user_configurable`: False esetén a típusra nem írható kivétel, és a kiküldés sem veszi figyelembe
    #   (biztonsági értesítések: belépés, új eszköz, MFA, jelszó, e-mail-ellenőrzés).
    # - `inbox_mode`: True esetén az értesítés az alkalmazáson belüli inboxba is bekerül (a push-sablonból).
    # - `required_group_permission`: a címzettnek ezzel a csoportjoggal kell rendelkeznie a `context.group_id`
    #   csoportban; ha meg van adva, a csoportkontextus kötelező (hiányában senki nem kapja meg).
    # - `action_kind`: az inbox-elemhez tartozó akció-kezelő (pl. "EVENT_INVITATION").
    category: str = "SYSTEM"
    user_configurable: bool = True
    inbox_mode: bool = False
    required_group_permission: Optional[str] = None
    # A típus csoport tartalmát hordozza, de nem kíván külön jogot: csoportkontextussal csak tag kaphatja és láthatja.
    members_only: ClassVar[bool] = False
    action_kind: Optional[str] = None
    context: NotificationContext = NotificationContext()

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
            logger.debug(False, {"error_type": type(e).__name__}, "A data szótárból hiányzott a data kulcs: Error messages: {e}")
            pass

    def with_context(
        self, *, group_id: UUID | None = None, entity_type: str | None = None, entity_id: UUID | None = None,
        actor_user_id: UUID | None = None, dedupe_key: str | None = None,
    ) -> Self:
        """Beállítja az értesítés kontextusát (a `data` snapshot után, így az a sablonokba nem kerül be)."""
        self.context = NotificationContext(
            group_id=group_id, entity_type=entity_type, entity_id=entity_id,
            actor_user_id=actor_user_id, dedupe_key=dedupe_key)
        return self
