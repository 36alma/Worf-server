import datetime
import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.errorhandel import AuthenticationError, ValidationError, RecordNotFoundError, PermissionDeniedError, InvalidTokenError
from db.session import SessionLocal
from models.files.files import Files
from models.files.file_group_shares import FileGroupSharesModel
from models.group.group_members_models import GroupMembers
from models.user.user_model import User
from models.group.groups_model import Groups
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, FileDownload,
    FileMetadata, FileDelete,
)
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient, MAX_FILE_SIZE_BYTES, ALLOWED_MIME_TYPES, magic
from services.files.utils.get.files_id import FileID
from services.files.audit_service import FileAuditService
from services.files.token_service import DownloadTokenService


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

    @staticmethod
    def _check_group_membership(db: Session, group_id: uuid.UUID,
                                user_id: uuid.UUID, ip: str) -> None:
        """Verify user is a member of the group. Raises PermissionDeniedError if not."""
        if not group_id:
            return
        membership = db.query(GroupMembers).filter(
            GroupMembers.group_id == group_id,
            GroupMembers.user_id == user_id,
        ).first()
        if not membership:
            raise PermissionDeniedError(message="You are not a member of this group.", ip=ip)

    @staticmethod
    def _check_file_access(file: Files, user_id: uuid.UUID, db: Session, ip: str) -> None:
        """
        Verify user has access to the file based on scope and ownership.
        For private scope: user must be owner.
        For group scope: user must be owner OR a member of the group.
        Additionally checks if file is shared with any group the user belongs to.
        Raises PermissionDeniedError if access is denied.
        """
        if file.owner_id == user_id:
            return

        # Check group scope membership
        if file.scope == "group" and file.group_id:
            membership = db.query(GroupMembers).filter(
                GroupMembers.group_id == file.group_id,
                GroupMembers.user_id == user_id,
            ).first()
            if membership:
                return

        # Check if file is shared with any group the user belongs to
        shared_group_ids = db.query(FileGroupSharesModel.group_id).filter(
            FileGroupSharesModel.file_id == file.id,
        ).subquery()
        membership = db.query(GroupMembers).filter(
            GroupMembers.group_id.in_(shared_group_ids),  # pyright: ignore[reportArgumentType]
            GroupMembers.user_id == user_id,
        ).first()
        if membership:
            return

        raise PermissionDeniedError(message="Access denied.", ip=ip)

    def _initiate_group_upload(
        self,
        body: UploadStart,
        user_id: uuid.UUID,
        ip: str,
    ) -> uuid.UUID:
        if not body.group_id:
            raise ValidationError(message="group_id is required for group scope.", ip=ip)
        try:
            group_id = uuid.UUID(body.group_id)
        except ValueError:
            raise ValidationError(message="Invalid group_id format.", ip=ip)

        with SessionLocal() as check_db:
            self._check_group_membership(check_db, group_id, user_id, ip)

            user = check_db.query(User).filter(User.id == user_id).first()
            if user and user.storage_limit_bytes is not None:
                used = check_db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.owner_id == user_id,
                    Files.deleted_at.is_(None),
                ).scalar()
                if used >= user.storage_limit_bytes:
                    raise HTTPException(status_code=413, detail="User storage limit reached.")

            group = check_db.query(Groups).filter(Groups.id == group_id).first()
            if not group:
                raise ValidationError(message="Group not found.", ip=ip)
            if group.storage_limit_bytes is not None:
                used = check_db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.group_id == group_id,
                    Files.deleted_at.is_(None),
                ).scalar()
                if used >= group.storage_limit_bytes:
                    raise HTTPException(status_code=413, detail="Group storage limit reached.")

        return group_id

    def _initiate_private_upload(
        self,
        body: UploadStart,
        user_id: uuid.UUID,
        ip: str,
    ) -> None:
        with SessionLocal() as check_db:
            user = check_db.query(User).filter(User.id == user_id).first()
            if user and user.storage_limit_bytes is not None:
                used = check_db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.owner_id == user_id,
                    Files.deleted_at.is_(None),
                ).scalar()
                if used >= user.storage_limit_bytes:
                    raise HTTPException(status_code=413, detail="User storage limit reached.")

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
            group_id = self._initiate_group_upload(body, user_id, ip)
        else:
            self._initiate_private_upload(body, user_id, ip)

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
        upload_config = self.storage.presigned_post(
            object_key=object_key,
            max_size_bytes=MAX_FILE_SIZE_BYTES,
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
            "presigned_post_url": upload_config["url"],
            "presigned_post_fields": upload_config["fields"],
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

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

            try:
                meta = self.storage.get_object_metadata(object_key)
            except Exception:
                raise HTTPException(status_code=404, detail="Uploaded object not found.")

            # SECURITY: a MIME típust a TÉNYLEGES tartalomból állapítjuk meg (magic),
            # nem a kliens által megadott content-type metaadatból, ami hamisítható
            # (pl. futtatható/HTML fájl image/png content-type-pal → tárolt XSS).
            if magic is not None:
                try:
                    head = self.storage.get_object_head_bytes(object_key, 4096)
                except Exception:
                    raise HTTPException(status_code=404, detail="Uploaded object not found.")
                detected_mime = magic.from_buffer(head, mime=True)
            else:
                # magic hiányában fail-closed: a kliens content-type-jában nem bízunk.
                detected_mime = None

            if not detected_mime or detected_mime not in ALLOWED_MIME_TYPES:
                try:
                    self.storage.delete_object(object_key)
                except Exception:
                    pass
                db.delete(db_file)
                db.commit()
                raise HTTPException(status_code=415, detail="File type not allowed.")

            db_file.size_bytes = meta["size"]
            db_file.mime_type = detected_mime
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

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

        # Generate a Redis-based download token instead of returning presigned URL directly
        token_service = DownloadTokenService()
        token = token_service.create_download_token(
            object_key=object_key,
            file_id=str(file_id),
            user_id=str(user_id),
            ip=ip,
        )

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="download",
            ip_address=ip,
        )

        return {
            "download_token": token,
            "expires_in": 3600,
        }

    def redeem_download_token(
        self,
        token: str,
        ip: str,
    ) -> str:
        token_service = DownloadTokenService()
        presigned_url = token_service.redeem_token(token, ip)
        if presigned_url is None:
            raise InvalidTokenError(message="Invalid or expired download token.", ip=ip)
        return presigned_url

    def get_file_metadata(
        self,
        bearer: Bearer,
        body: FileMetadata,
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

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip)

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

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip)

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
