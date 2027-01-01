import uuid
from typing import Any

from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.files.files_audit_logs import FileAuditLog
from models.files.files_audit_metadata import FileAuditMetadata
from core.errorhandel import RecordNotFoundError, PermissionDeniedError
from services.files import access_control
from services.files.access_control import Capability


class FileAuditService:

    @staticmethod
    def log_action(
        user_id: uuid.UUID,
        action: str,
        file_id: uuid.UUID | None = None,
        folder_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        metadata: dict[str, str | None] | None = None,
    ) -> FileAuditLog:
        # GDPR: nyílt IP-t nem tárolunk (a megosztott link névtelen látogatójáét sem); a paraméter a hívók
        # miatt marad.
        with SessionLocal() as db:
            entry = FileAuditLog(
                file_id=file_id,
                folder_id=folder_id,
                user_id=user_id,
                action=action,
                ip_address=None,
            )
            db.add(entry)
            db.flush()

            if metadata:
                for key, value in metadata.items():
                    db.add(FileAuditMetadata(
                        audit_log_id=entry.id,
                        key=key,
                        value=value,
                    ))

            db.commit()
            db.refresh(entry)
            return entry

    @staticmethod
    def get_audit_logs(
        file_id: uuid.UUID,
        requesting_user_id: uuid.UUID,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        with SessionLocal() as db:
            file = db.query(Files).filter(Files.id == file_id).first()
            if not file:
                raise RecordNotFoundError(message="File not found.", extra={})

            if not access_control.has_file_capability(
                db, file, requesting_user_id, Capability.VIEW
            ):
                raise PermissionDeniedError(
                    message="You do not have permission to view audit logs for this file.",
                    extra={},
                )

            total = db.query(FileAuditLog).filter(
                FileAuditLog.file_id == file_id,
            ).count()

            rows = (
                db.query(FileAuditLog)
                .filter(FileAuditLog.file_id == file_id)
                .order_by(FileAuditLog.timestamp.desc())
                .offset(offset)
                .limit(limit)
                .all()
            )

            items: list[dict[str, Any]] = []
            for row in rows:
                metadata_list = [
                    {"key": m.key, "value": m.value}
                    for m in row.metadata_entries
                ]
                ts = row.timestamp
                ts_str = ts.isoformat()
                items.append({
                    "id": str(row.id),
                    "file_id": str(row.file_id) if row.file_id else None,
                    "user_id": str(row.user_id),
                    "action": row.action,
                    "ip_address": row.ip_address,
                    "timestamp": ts_str,
                    "metadata": metadata_list,
                })

            return items, total

    @staticmethod
    def get_folder_audit_logs(
        folder_id: uuid.UUID,
        requesting_user_id: uuid.UUID,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        with SessionLocal() as db:
            folder = db.query(Folders).filter(Folders.id == folder_id).first()
            if not folder:
                raise RecordNotFoundError(message="Folder not found.", extra={})

            if not access_control.has_folder_capability(
                db, folder, requesting_user_id, Capability.VIEW
            ):
                raise PermissionDeniedError(
                    message="You do not have permission to view audit logs for this folder.",
                    extra={},
                )

            total = db.query(FileAuditLog).filter(
                FileAuditLog.folder_id == folder_id,
            ).count()

            rows = (
                db.query(FileAuditLog)
                .filter(FileAuditLog.folder_id == folder_id)
                .order_by(FileAuditLog.timestamp.desc())
                .offset(offset)
                .limit(limit)
                .all()
            )

            items: list[dict[str, Any]] = []
            for row in rows:
                metadata_list = [
                    {"key": m.key, "value": m.value}
                    for m in row.metadata_entries
                ]
                ts = row.timestamp
                ts_str = ts.isoformat()
                items.append({
                    "id": str(row.id),
                    "folder_id": str(row.folder_id) if row.folder_id else None,
                    "user_id": str(row.user_id),
                    "action": row.action,
                    "ip_address": row.ip_address,
                    "timestamp": ts_str,
                    "metadata": metadata_list,
                })

            return items, total
