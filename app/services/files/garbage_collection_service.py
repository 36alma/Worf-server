import uuid
from typing import Any

from core.errorhandel import RecordNotFoundError
from core import logger
from db.session import SessionLocal
from models.files.files import Files
from services.files import access_control
from services.files.main import ObjectStorageClient
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID


class FileGarbageCollectionService:

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        self.audit = FileAuditService()
        self.file_id_codec = FileID()

    def get_trash(
        self,
        user_id: uuid.UUID,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        with SessionLocal() as db:
            base = db.query(Files).filter(
                access_control.owned_condition(Files, user_id),
                Files.deleted_at.is_not(None),
            )

            total = base.count()

            rows = (
                base
                .order_by(Files.deleted_at.desc())
                .offset(offset)
                .limit(limit)
                .all()
            )

            items: list[dict[str, Any]] = []
            for f in rows:
                uploaded_at = f.uploaded_at
                uploaded_ts = uploaded_at.isoformat() if uploaded_at else None

                deleted_at = f.deleted_at
                deleted_ts = deleted_at.isoformat() if deleted_at else None

                items.append({
                    "id": self.file_id_codec.encode(f.id),
                    "original_name": f.original_name,
                    "mime_type": f.mime_type,
                    "size_bytes": f.size_bytes,
                    "scope": f.scope,
                    "deleted_at": deleted_ts,
                    "uploaded_at": uploaded_ts,
                })

            return items, total

    def restore_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID,
        ip: str,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            db_file = db.query(Files).filter(
                Files.id == file_id,
                access_control.owned_condition(Files, user_id),
                Files.deleted_at.is_not(None),
            ).first()

            if not db_file:
                raise RecordNotFoundError(message="File not found in trash.", extra={}, ip=ip)

            db_file.deleted_at = None
            db.commit()

            original_name = db_file.original_name

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="restore",
            ip_address=ip,
        )

        return {
            "id": str(file_id),
            "original_name": original_name,
            "deleted_at": None,
        }

    def permanent_delete_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID,
        ip: str,
    ) -> None:
        with SessionLocal() as db:
            db_file = db.query(Files).filter(
                Files.id == file_id,
                access_control.owned_condition(Files, user_id),
            ).first()

            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

            # SECURITY FIX: Log storage deletion errors instead of silently ignoring
            try:
                self.storage.delete_object(object_key)
            except Exception as e:
                logger.error(ip, {"error_type": type(e).__name__, "object_key": str(object_key), "error_message": str(e)}, "Failed to delete object from storage.")
                # Continue with DB deletion - cleanup scheduler will retry

            db.delete(db_file)
            db.commit()
