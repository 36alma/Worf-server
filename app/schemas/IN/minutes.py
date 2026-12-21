import datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from schemas.IN.bearer import Bearer


class MeetingMinutesCreate(Bearer):
    group_id: str
    subject: str
    meeting_date: datetime.datetime
    location: Optional[str] = None
    calendar_event_id: Optional[str] = None
    minute_taker_id: str


class MeetingMinutesModify(Bearer):
    group_id: str
    minutes_id: str
    subject: Optional[str] = None
    location: Optional[str] = None
    meeting_date: Optional[datetime.datetime] = None
    calendar_event_id: Optional[str] = None
    minute_taker_id: Optional[str] = None


class MeetingMinutesDelete(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesGet(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesList(Bearer):
    group_id: str
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=100)
    status: Optional[str] = None
    date_from: Optional[datetime.datetime] = None
    date_to: Optional[datetime.datetime] = None
    tag: Optional[str] = Field(default=None, max_length=100)
    # False (alap) = csak a nem archiváltak, True = csak az archiváltak, null = mind
    archived: Optional[bool] = False
    # Csak az ehhez a naptáreseményhez kötött jegyzőkönyvek (a naptár nézethez).
    calendar_event_id: Optional[str] = None


class MeetingMinutesArchive(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesUnarchive(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesTrashList(Bearer):
    group_id: str
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=100)


class MeetingMinutesTrashRestore(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesTagsChange(Bearer):
    group_id: str
    minutes_id: str
    tags: list[Annotated[str, Field(max_length=100)]] = Field(min_length=1, max_length=10)


class MeetingMinutesTagList(Bearer):
    group_id: str


class AgendaItemCreate(Bearer):
    group_id: str
    minutes_id: str
    sort_order: int
    title: str
    # content_html: szabad, rich text HTML (Word-dokumentum-szerű szerkesztés,
    # a rich text szerkesztő generálja, @mention/`/`parancs chipekkel) - a
    # szerver mindig újra-szanitizálja mentés előtt
    # (services/minutes/utils/richtext/sanitize.py). Feladat létrehozása nem
    # külön mezőn/entitáson keresztül történik, hanem a szövegbe írt `/task`
    # paranccsal (lásd a `/` parancs-katalógust, /v1/palette/list-commands).
    content_html: Optional[str] = None
    presenter_id: Optional[str] = None


class AgendaItemModify(Bearer):
    group_id: str
    agenda_item_id: str
    sort_order: Optional[int] = None
    title: Optional[str] = None
    content_html: Optional[str] = None
    presenter_id: Optional[str] = None


class AgendaItemDelete(Bearer):
    group_id: str
    agenda_item_id: str


class ParticipantAdd(Bearer):
    group_id: str
    minutes_id: str
    role: str
    user_id: Optional[str] = None
    display_name: Optional[str] = None
    # Jelenlét mértéke: FULL / PARTIAL / ABSENT
    presence: Optional[str] = None
    # Jelenlét módja: IN_PERSON / ONLINE (ABSENT esetén figyelmen kívül marad)
    attendance_mode: Optional[str] = None
    presence_note: Optional[str] = Field(default=None, max_length=255)


class ParticipantModify(Bearer):
    group_id: str
    participant_id: str
    role: Optional[str] = None
    display_name: Optional[str] = None
    # null = nem változik, üres string = törlés
    presence: Optional[str] = None
    attendance_mode: Optional[str] = None
    presence_note: Optional[str] = Field(default=None, max_length=255)


class ParticipantRemove(Bearer):
    group_id: str
    participant_id: str


class AttachmentLink(Bearer):
    group_id: str
    minutes_id: str
    file_id: str
    label: Optional[str] = None


class AttachmentUnlink(Bearer):
    group_id: str
    attachment_id: str


class MeetingMinutesExportPdf(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesFinalize(Bearer):
    group_id: str
    minutes_id: str


class WitnessVote(Bearer):
    group_id: str
    minutes_id: str
    decision: Literal["APPROVE", "REJECT"]
    reason: Optional[str] = None


class MeetingMinutesRevise(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesRecall(Bearer):
    group_id: str
    minutes_id: str
    # A regisztrált hitelesítők értesítést kapnak, hogy a szavazatuk elvesztette a hatályát
    # (a hívó kivételével). `false`: csendes visszavonás.
    notify: bool = True


class MinuteTakerCandidates(Bearer):
    group_id: str
    # Elhagyható (létrehozó űrlap): ha megadják, a jegyzőkönyv jelenlegi hitelesítői kizárva.
    minutes_id: Optional[str] = None
    query: str = ""
    limit: int = Field(default=20, ge=1, le=50)


class WitnessCandidates(Bearer):
    group_id: str
    # Elhagyható (pl. az import review-lépésében még nincs jegyzőkönyv): ilyenkor csoport-szintű lista,
    # résztvevő-jelzők nélkül. Megadva a jegyzőkönyvvezető kizárva, a meglévő résztvevők jelölve.
    minutes_id: Optional[str] = None
    query: str = ""
    limit: int = Field(default=20, ge=1, le=50)


class WitnessPending(Bearer):
    group_id: str
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=100)


class WitnessPendingAll(Bearer):
    page_number: int = Field(default=1, ge=1)
    load_number: int = Field(default=20, ge=1, le=100)


class MeetingMinutesVersions(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesRestore(Bearer):
    group_id: str
    minutes_id: str


class MeetingMinutesImportAnalyze(Bearer):
    group_id: str
    file_id: str


class ImportConfirmAgendaItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sort_order: int
    title: str
    # content: nyers, még HTML-lé nem alakított AI-kinyert szöveg - a route
    # alakítja HTML-lé (PlainTextToRichTextHtml) és szanitizálja mentés előtt.
    content: Optional[str] = None
    presenter_id: Optional[str] = None


class ImportConfirmParticipant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    user_id: Optional[str] = None
    display_name: Optional[str] = None


class MeetingMinutesImportConfirm(Bearer):
    group_id: str
    subject: str
    meeting_date: datetime.datetime
    location: Optional[str] = None
    calendar_event_id: Optional[str] = None
    minute_taker_id: str
    source_file_id: Optional[str] = None
    agenda_items: list[ImportConfirmAgendaItem] = []
    participants: list[ImportConfirmParticipant] = []


class ParticipantCalendarCandidates(Bearer):
    group_id: str
    minutes_id: str
    # Hiányában a jegyzőkönyvhöz kötött esemény.
    calendar_event_id: Optional[str] = None


class EventParticipantSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    role: str = "ATTENDEE"
    # Hiányában a naptár jelenléti jelöléséből töltődik elő (ott volt → FULL, nem → ABSENT).
    presence: Optional[str] = None
    attendance_mode: Optional[str] = None
    presence_note: Optional[str] = Field(default=None, max_length=255)


class ParticipantConfirmFromEvent(Bearer):
    group_id: str
    minutes_id: str
    # Személyenként szerep és jelenlét. Ha valaki a `selected_user_ids`-ben is szerepel, ez az irányadó.
    participants: list[EventParticipantSelection] = Field(default=[], max_length=500)
    # Régi forma: mindenki ATTENDEE szerepkörrel.
    selected_user_ids: list[str] = []


class MentionSearchUsers(Bearer):
    group_id: str
    query: str
    limit: int = Field(default=10, ge=1, le=25)
