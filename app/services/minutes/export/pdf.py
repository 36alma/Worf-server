from pathlib import Path
from uuid import UUID

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML
from weasyprint.urls import URLFetcher

from core import AppError, logger
from schemas.JSON.minutes.detail import MeetingMinutesDetailSchema
from services.user.utils.get.user_fullname import GetUserFullName

# Abszolút útvonal (nem a munkakönyvtárhoz relatív, mint a mail-sablonoké),
# hogy a render a hívó cwd-jétől (pl. teszt vs. `cd app && python main.py`)
# függetlenül is megtalálja a sablont.
_TEMPLATE_ROOT = str(Path(__file__).resolve().parents[3] / "conf" / "templates" / "minutes" / "pdf")
_TEMPLATE_FILE = "meeting_minutes.html"


_ROLE_LABELS = {
    "ATTENDEE": "Résztvevő",
    "CHAIR": "Elnök",
    "LEADER": "Levezető",
    "MINUTE_TAKER": "Jegyzőkönyvvezető",
    "WITNESS": "Hitelesítő",
}
_PRESENCE_LABELS = {"FULL": "Teljes", "PARTIAL": "Részben", "ABSENT": "Távol volt"}
_ATTENDANCE_MODE_LABELS = {"IN_PERSON": "személyesen", "ONLINE": "online"}


def _enum_value(value: object) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value))


def _presence_label(presence: object, attendance_mode: object, presence_note: str | None) -> str:
    """Pl. „Részben, online – 10:30-tól”; üres, ha semmi nincs rögzítve."""
    presence_value = _enum_value(presence)
    mode_value = _enum_value(attendance_mode)
    parts = [
        label for label in (
            _PRESENCE_LABELS.get(presence_value, presence_value) if presence_value else None,
            _ATTENDANCE_MODE_LABELS.get(mode_value, mode_value) if mode_value else None,
        ) if label
    ]
    label = ", ".join(parts)
    if presence_note:
        label = f"{label} – {presence_note}" if label else presence_note
    return label


def _resolve_display_name(ip: str, user_id: UUID | None, display_name: str | None) -> str:
    if display_name:
        return display_name
    if user_id is None:
        return "Ismeretlen"
    try:
        return GetUserFullName(ip=ip, user_id=user_id)
    except Exception as e:
        logger.warning(ip, {"error_type": type(e).__name__}, "A felhasználó neve nem oldható fel, azonosító kerül a PDF-be.")
        return str(user_id)


class MeetingMinutesPdfHtml:
    """Egy `MeetingMinutesDetailSchema`-ból renderel HTML-t (str-ként) - a PDF alapja.

    Külön lépés, mert az idempotens exporthoz a HTML lenyomata kell a (drága) PDF-generálás előtt.
    A hívó-specifikus adatok (`viewer`, alkalmassági jelzők) nem kerülnek a HTML-be, így a lenyomat
    csak a dokumentum tartalmától függ (az élőben feloldott nevek viszont igen).
    """

    def __new__(cls, ip: str, minutes_detail: MeetingMinutesDetailSchema) -> str:  # type: ignore[misc]
        minute_taker_name = None
        if minutes_detail.minute_taker_id is not None:
            minute_taker_name = _resolve_display_name(ip, minutes_detail.minute_taker_id, None)

        participants = [
            {
                "display_name": _resolve_display_name(ip, participant.user_id, participant.display_name),
                "role": _ROLE_LABELS.get(_enum_value(participant.role) or "", _enum_value(participant.role)),
                "group_role_name": participant.group_role_name,
                "presence": _presence_label(
                    participant.presence, participant.attendance_mode, participant.presence_note),
            }
            for participant in minutes_detail.participants
        ]

        agenda_items = [
            {"title": item.title, "content_html": item.content_html}
            for item in minutes_detail.agenda_items
        ]

        env = Environment(
            loader=FileSystemLoader(_TEMPLATE_ROOT),
            autoescape=select_autoescape(["html", "xml"]),
        )
        template = env.get_template(_TEMPLATE_FILE)
        return template.render(
            subject=minutes_detail.subject,
            meeting_date=minutes_detail.meeting_date.strftime("%Y.%m.%d %H:%M"),
            location=minutes_detail.location,
            minute_taker_name=minute_taker_name,
            status=minutes_detail.status,
            version=minutes_detail.version,
            agenda_items=agenda_items,
            participants=participants,
        )


class MeetingMinutesPdfRender:
    """A `MeetingMinutesPdfHtml` kimenetéből PDF-et (bytes) készít."""

    def __new__(cls, ip: str, html: str) -> bytes:  # type: ignore[misc]
        # A sablon nem tölt be semmit: a tartalomból se lehessen helyi fájlt vagy belső címet elérni (SSRF).
        fetcher = URLFetcher(allowed_protocols={"data"})
        pdf_result = HTML(string=html, url_fetcher=fetcher).write_pdf()  # pyright: ignore[reportUnknownMemberType]
        if not isinstance(pdf_result, bytes):
            raise AppError(ip=ip, message="A PDF generálás nem adott vissza tartalmat.", extra={})
        return pdf_result


class MeetingMinutesPdfExport:
    """Egy `MeetingMinutesDetailSchema`-ból renderel PDF-et (bytes-ként).

    Nem ír adatbázisba és nem tölt fel semmit - tiszta render függvény.
    """

    def __new__(cls, ip: str, minutes_detail: MeetingMinutesDetailSchema) -> bytes:  # type: ignore[misc]
        return MeetingMinutesPdfRender(ip=ip, html=MeetingMinutesPdfHtml(ip=ip, minutes_detail=minutes_detail))
