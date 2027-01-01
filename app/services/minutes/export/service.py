from services.audit import writer as audit
from services.audit.actions import AuditAction
import hashlib
from uuid import UUID

from services.minutes.export.pdf import MeetingMinutesPdfHtml, MeetingMinutesPdfRender
from services.minutes.export.persist import PersistMeetingMinutesPdf
from services.minutes.minutes import MeetingMinutesServices

EXPORT_LABEL = "Exportált PDF"


class MinutesPdfExportService:
    """Idempotens jegyzőkönyv-PDF export: azonos tartalomra ugyanazt a fájlt adja vissza.

    A kulcs a renderelt HTML SHA-256 lenyomata (a PDF-bájtok metaadata miatt a PDF-et nem
    hash-eljük). A lenyomat minden bemenetet lefed: tárgy, dátum, helyszín, státusz, verzió,
    napirend, valamint az élőben feloldott jegyzőkönyvvezető/résztvevő nevek. A PDF nem listázza
    a mellékleteket, ezért az "Exportált PDF" melléklet csatolása nem változtatja a következő
    export tartalmát.

    Egyidejű hívásoknál elvileg két azonos fájl is létrejöhet (a lenyomat-index nem egyedi) -
    ez tudatosan megengedett: az eredmény helyes, csak felesleges fájl.
    """

    @classmethod
    def export(
        cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID,
    ) -> tuple[UUID, bool]:
        """(file_id, cached): `cached` igaz, ha meglévő fájlt adtunk vissza, és nem készült új."""
        minutes_service = MeetingMinutesServices()
        detail = minutes_service.get(ip=ip, minutes_id=minutes_id, group_id=group_id)
        html = MeetingMinutesPdfHtml(ip=ip, minutes_detail=detail)
        content_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()
        audit.record_now(AuditAction.MINUTES_EXPORTED, actor=actor_user_id, target_type="minutes",
                         target_id=minutes_id, group_id=group_id)

        cached_file_id = minutes_service.find_export_file(
            ip=ip, minutes_id=minutes_id, group_id=group_id, content_hash=content_hash)
        if cached_file_id is not None:
            return cached_file_id, True

        pdf_bytes = MeetingMinutesPdfRender(ip=ip, html=html)
        file_id = PersistMeetingMinutesPdf(
            ip=ip, group_id=group_id, actor_user_id=actor_user_id,
            subject=detail.subject, pdf_bytes=pdf_bytes,
        )
        minutes_service.link_attachment(
            ip=ip, minutes_id=minutes_id, group_id=group_id, file_id=file_id,
            actor_user_id=actor_user_id, label=EXPORT_LABEL, content_hash=content_hash,
        )
        return file_id, False
