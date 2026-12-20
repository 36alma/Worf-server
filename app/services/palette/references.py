from html.parser import HTMLParser
from typing import Callable, Final, NamedTuple
from uuid import UUID

from core import ValidationError
from services.files.utils.get.files_id import FileID
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.palette.catalog import REFERENCE_TYPES
from services.post.utils.get.post_id_cover import PostIDCover
from services.task.utils.get.cover import TaskIDCorver

_minutes_id_codec = MeetingMinutesIDCorver()
_task_id_codec = TaskIDCorver()
_post_id_codec = PostIDCover()
_file_id_codec = FileID()


def _decode_event_id(raw_id: str) -> UUID:
    # A naptáresemény azonosítója a REST API-ban is sima UUID (nincs opaque kódolás).
    return UUID(raw_id)


# Entitástípusonként a chip `data-command-id` értékének dekódolója - a kulcsoknak
# meg kell egyezniük a `catalog.REFERENCE_TYPES`-szal.
_DECODERS: Final[dict[str, Callable[[str], UUID]]] = {
    "task": _task_id_codec.decode,
    "event": _decode_event_id,
    "post": lambda raw_id: _post_id_codec.decode(ip="Unknown", post_id_encrypted=raw_id),
    "minutes": _minutes_id_codec.decode,
    "file": _file_id_codec.decode,
}


class Reference(NamedTuple):
    type: str
    id: UUID


class _ReferenceCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.references: set[Reference] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "span":
            return
        attr_map = dict(attrs)
        reference_type = attr_map.get("data-command-type")
        raw_id = attr_map.get("data-command-id")
        if reference_type is None or not raw_id or reference_type not in REFERENCE_TYPES:
            return
        try:
            self.references.add(Reference(reference_type, _DECODERS[reference_type](raw_id)))
        except Exception:
            # Hibás/hamisított data-command-id csendben kihagyva - a hivatkozás
            # kinyerés best-effort, nem szabad a mentést elhasalnia miatta.
            pass


def ExtractReferences(html: str | None) -> set[Reference]:
    """Kinyeri a szanitizált rich text HTML-ből a `/` parancsokkal beszúrt
    hivatkozás-chipeket (`data-command-type` + `data-command-id` attribútum-pár),
    entitástípus + dekódolt UUID párokként.
    """
    if not html:
        return set()
    collector = _ReferenceCollector()
    collector.feed(html)
    return collector.references


def EnsureNoSelfReference(
    html: str | None, owner_type: str, owner_id: UUID, ip: str | bool = False,
) -> None:
    """Megakadályozza, hogy egy elem a saját rich text mezőjébe önmagát hívja be
    (pl. egy fájl önmagára, egy poszt saját magára hivatkozzon).

    A tulajdonos (`owner_type` + `owner_id`) az a `task`/`event`/`post`/`minutes`/
    `file` elem, amelyiknek a szövegét mentjük; ha a `html` bármelyik chipje ugyanerre
    az elemre mutat, 422-t dob. Más típusú, de azonos UUID-jú elem nem számít
    önhivatkozásnak.
    """
    if Reference(owner_type, owner_id) in ExtractReferences(html):
        raise ValidationError(
            message="Egy elem nem hivatkozhat önmagára.",
            extra={"owner_type": str(owner_type), "owner_id": str(owner_id)},
            ip=ip,
            client_message="Egy elem nem hivatkozhat önmagára.",
        )
