import datetime
import uuid
from typing import Any

from fastapi import HTTPException

from core.errorhandel import AuthenticationError, ValidationError, RecordNotFoundError
from core import config
from db.session import SessionLocal
from models.files.files import Files
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, FileDownload,
    FileMetadata, FileDelete,
)
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient, MAX_FILE_SIZE_BYTES
from services.files.utils.get.files_id import FileID
from services.files.audit_service import FileAuditService


class FileUploadService:

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        self.file_id_codec = FileID()
        self.audit = FileAuditService()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def initiate_upload(
        self,
        bearer: Bearer,
        body: UploadStart,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        scope = body.scope
        group_id: uuid.UUID | None = None
        if scope == "group":
            if not body.group_id:
                raise ValidationError(message="group_id is required for group scope.", ip=ip)
            try:
                group_id = uuid.UUID(body.group_id)
            except ValueError:
                raise ValidationError(message="Invalid group_id format.", ip=ip)

        file_id = uuid.uuid4()
        with SessionLocal() as db:
            db_file = Files(
                id=file_id,
                original_name=body.filename,
                mime_type=body.mime_type,
                owner_id=user_id,
                scope=scope,
                group_id=group_id,
            )
            db.add(db_file)
            db.commit()

        object_key = ObjectStorageClient.build_object_key(scope, user_id, file_id, group_id)
        presigned_url = self.storage.presigned_put_url(
            object_key=object_key,
            content_type=body.mime_type,
        )

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="upload",
            ip_address=ip,
            metadata={"filename": body.filename, "scope": scope},
        )

        return {
            "upload_id": str(file_id),
            "presigned_url": presigned_url,
            "file_id": self.file_id_codec.encode(file_id),
            "expires_in": 3600,
        }

    def complete_upload(
        self,
        bearer: Bearer,
        body: UploadComplete,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

            try:
                meta = self.storage.get_object_metadata(object_key)
            except Exception:
                raise HTTPException(status_code=500, detail="Uploaded object not found in storage.")

            db_file.size_bytes = meta["size"]
            db_file.mime_type = meta.get("content_type") or db_file.mime_type
            db.commit()

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="upload",
            ip_address=ip,
            metadata={"status": "completed", "size_bytes": str(meta["size"])},
        )

        return {
            "file_id": body.file_id,
            "original_name": db_file.original_name,
            "mime_type": db_file.mime_type or "",
            "size_bytes": db_file.size_bytes or 0,
        }

    def request_download_token(
        self,
        bearer: Bearer,
        body: FileDownload,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

        presigned_url = self.storage.presigned_get_url(object_key=object_key)

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="download",
            ip_address=ip,
        )

        return {
            "download_token": presigned_url,
            "expires_in": 3600,
        }

    def redeem_download_token(
        self,
        token: str,
        ip: str,
    ) -> str:
        return token

    def get_file_metadata(
        self,
        bearer: Bearer,
        body: FileMetadata,
        ip: str,
    ) -> dict[str, Any]:
        self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            uploaded_at = db_file.uploaded_at
            ts = uploaded_at.isoformat() if uploaded_at else ""

            return {
                "file_id": body.file_id,
                "original_name": db_file.original_name,
                "mime_type": db_file.mime_type,
                "size_bytes": db_file.size_bytes,
                "uploaded_at": ts,
                "scope": db_file.scope,
            }

    def delete_file(
        self,
        bearer: Bearer,
        body: FileDelete,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            db_file.deleted_at = datetime.datetime.now()
            db.commit()

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="delete",
            ip_address=ip,
        )

        return {
            "file_id": body.file_id,
            "message": "File moved to trash.",
        }
