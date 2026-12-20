import uuid
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, logger
from db.session import SessionLocal
from models.files.files import Files
from services.files.audit_service import FileAuditService
from services.files.main import ObjectStorageClient


class PersistMeetingMinutesPdf:
    """Egy már legenerált jegyzőkönyv-PDF-et ment el a meglévő Files modulba,
    `Files` sorként (scope=group).

    Nem a kliens-feltöltési (`initiate_upload`/`complete_upload`) folyamatot
    használja - az presigned POST-ra épül, kliensoldali feltöltésre -, hanem
    közvetlenül reprodukálja ugyanazt a mintát szerver-oldali tartalomra: a
    `Files` sor és az objektum-tárolóba írás egyetlen lépésben történik, mivel
    a méret/mime_type már ismert (nincs "befejezés" lépés, mint a kliens
    esetében).
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_id: UUID,
        actor_user_id: UUID,
        subject: str,
        pdf_bytes: bytes,
    ) -> UUID:
        file_id = uuid.uuid4()
        storage = ObjectStorageClient()
        object_key = ObjectStorageClient.build_object_key("group", actor_user_id, file_id, group_id)

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_file = Files(
                        id=file_id,
                        original_name=f"{subject}.pdf",
                        mime_type="application/pdf",
                        size_bytes=len(pdf_bytes),
                        owner_id=actor_user_id,
                        scope="group",
                        group_id=group_id,
                        folder_id=None,
                    )
                    Session.add(db_file)
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen PDF-fájl rekord létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Váratlan adatbázishiba PDF-fájl rekord létrehozásakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})

        storage.upload_bytes(object_key, pdf_bytes, content_type="application/pdf")

        FileAuditService.log_action(
            file_id=file_id,
            user_id=actor_user_id,
            action="upload",
            ip_address=ip,
            metadata={"filename": f"{subject}.pdf", "scope": "group", "source": "minutes_export"},
        )
        logger.info(ip, {"file_id": str(file_id)}, "Jegyzőkönyv PDF export elmentve a Files modulba.")
        return file_id
