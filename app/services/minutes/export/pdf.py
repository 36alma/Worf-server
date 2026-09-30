from pathlib import Path
from uuid import UUID

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from core import AppError
from schemas.JSON.minutes.detail import MeetingMinutesDetailSchema
from services.user.utils.get.user_fullname import GetUserFullName

# Abszolút útvonal (nem a munkakönyvtárhoz relatív, mint a mail-sablonoké),
# hogy a render a hívó cwd-jétől (pl. teszt vs. `cd app && python main.py`)
# függetlenül is megtalálja a sablont.
_TEMPLATE_ROOT = str(Path(__file__).resolve().parents[3] / "conf" / "templates" / "minutes" / "pdf")
_TEMPLATE_FILE = "meeting_minutes.html"


def _resolve_display_name(ip: str, user_id: UUID | None, display_name: str | None) -> str:
    if display_name:
        return display_name
    if user_id is None:
        return "Ismeretlen"
    try:
        return GetUserFullName(ip=ip, user_id=user_id)
    except Exception:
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
                "role": participant.role,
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
        pdf_result = HTML(string=html).write_pdf()  # pyright: ignore[reportUnknownMemberType]
        if not isinstance(pdf_result, bytes):
            raise AppError(ip=ip, message="A PDF generálás nem adott vissza tartalmat.")
        return pdf_result


class MeetingMinutesPdfExport:
    """Egy `MeetingMinutesDetailSchema`-ból renderel PDF-et (bytes-ként).

    Nem ír adatbázisba és nem tölt fel semmit - tiszta render függvény.
    """

    def __new__(cls, ip: str, minutes_detail: MeetingMinutesDetailSchema) -> bytes:  # type: ignore[misc]
        return MeetingMinutesPdfRender(ip=ip, html=MeetingMinutesPdfHtml(ip=ip, minutes_detail=minutes_detail))
