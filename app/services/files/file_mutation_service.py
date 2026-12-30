import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.errorhandel import (
    AuthenticationError, ValidationError, RecordNotFoundError,
    PermissionDeniedError, BusinessRuleError,
)
from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.group.groups_model import Groups
from models.user.user_model import User
from schemas.IN.bearer import Bearer
from schemas.IN.files import FileRename, FileMove, FileCopy
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.files import access_control
from services.files.access_control import Capability


class FileMutationService:
    """Fájl-szintű átnevezés/mozgatás/másolás.

    Ugyanazt a vázat követi, mint a `FolderService` mappaműveletei: bearer
    feloldás -> ID dekódolás -> `SessionLocal` -> jogkör-ellenőrzés ->
    mutáció -> audit log. Nem engedünk scope-váltó mozgatást/másolást
    (private<->group) - ez a mappastruktúra-spec nyitott kérdéseinek egyike,
    amit egy jövőbeli körben, tulajdonjog-döntés után lehet feloldani.
    """

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()
        self.audit = FileAuditService()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def _decode_file_id(self, encoded: str, ip: str) -> uuid.UUID:
        try:
            return self.file_id_codec.decode(encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

    @staticmethod
    def _get_file_or_404(db: Session, file_id: uuid.UUID, ip: str) -> Files:
        db_file = db.query(Files).filter(
            Files.id == file_id, Files.deleted_at.is_(None)).first()
        if not db_file:
            raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)
        return db_file

    @staticmethod
    def _check_file_access(
        db: Session, db_file: Files, user_id: uuid.UUID, ip: str, capability: Capability,
    ) -> None:
        if not access_control.has_file_capability(db, db_file, user_id, capability):
            raise PermissionDeniedError(message="Access denied.", extra={}, ip=ip)

    def _resolve_target_folder(
        self,
        db: Session,
        folder_id_encoded: str | None,
        scope: str,
        group_id: uuid.UUID | None,
        user_id: uuid.UUID,
        ip: str,
    ) -> uuid.UUID | None:
        """Feloldja és ellenőrzi a cél mappát - a mappa scope/group_id-jének
        egyeznie kell a fájléval (nincs scope-váltó mozgatás/másolás), és
        UPLOAD jogkör szükséges rajta, ugyanaz a szabály, mint feltöltéskor
        (lásd `FileUploadService._resolve_target_folder`)."""
        if not folder_id_encoded:
            return None

        try:
            folder_id = self.folder_id_codec.decode(folder_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        folder = db.query(Folders).filter(
            Folders.id == folder_id, Folders.deleted_at.is_(None)).first()
        if not folder:
            raise RecordNotFoundError(message="Folder not found.", extra={}, ip=ip)

        if folder.scope != scope or folder.group_id != group_id:
            raise BusinessRuleError(
                message="Folder scope/group_id must match the file's scope/group_id.", extra={}, ip=ip)

        if not access_control.has_folder_capability(db, folder, user_id, Capability.UPLOAD):
            raise PermissionDeniedError(
                message="You do not have upload permission on this folder.", extra={}, ip=ip)

        return folder_id

    @staticmethod
    def check_quota(
        db: Session, scope: str, owner_id: uuid.UUID, group_id: uuid.UUID | None,
        additional_bytes: int, ip: str,
    ) -> None:
        """Ugyanaz a kvóta-ellenőrzés, mint feltöltéskor
        (`FileUploadService._initiate_private_upload`/`_initiate_group_upload`),
        csak a másolandó méretével (fájl vagy teljes mappa) megnövelt összeggel."""
        if scope == "group" and group_id is not None:
            group = db.query(Groups).filter(Groups.id == group_id).first()
            if group and group.storage_limit_bytes is not None:
                used = db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.group_id == group_id, Files.deleted_at.is_(None),
                ).scalar()
                if used + additional_bytes >= group.storage_limit_bytes:
                    raise HTTPException(status_code=413, detail="Group storage limit reached.")
        else:
            user = db.query(User).filter(User.id == owner_id).first()
            if user and user.storage_limit_bytes is not None:
                used = db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.owner_id == owner_id, Files.deleted_at.is_(None),
                ).scalar()
                if used + additional_bytes >= user.storage_limit_bytes:
                    raise HTTPException(status_code=413, detail="User storage limit reached.")

    # ------------------------------------------------------------------

    def rename_file(self, bearer: Bearer, body: FileRename, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        file_id = self._decode_file_id(body.file_id, ip)

        with SessionLocal() as db:
            db_file = self._get_file_or_404(db, file_id, ip)
            self._check_file_access(db, db_file, user_id, ip, Capability.EDIT)
            db_file.original_name = body.name
            db.commit()

        self.audit.log_action(
            file_id=file_id, user_id=user_id, action="rename",
            ip_address=ip, metadata={"name": body.name},
        )
        return {"file_id": body.file_id, "original_name": body.name}

    def move_file(self, bearer: Bearer, body: FileMove, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        file_id = self._decode_file_id(body.file_id, ip)

        with SessionLocal() as db:
            db_file = self._get_file_or_404(db, file_id, ip)
            self._check_file_access(db, db_file, user_id, ip, Capability.EDIT)

            target_folder_id = self._resolve_target_folder(
                db, body.target_folder_id, db_file.scope, db_file.group_id, user_id, ip)

            db_file.folder_id = target_folder_id
            db.commit()

        self.audit.log_action(
            file_id=file_id, user_id=user_id, action="move",
            ip_address=ip, metadata={"target_folder_id": body.target_folder_id},
        )
        return {"file_id": body.file_id, "folder_id": body.target_folder_id}

    def copy_file(self, bearer: Bearer, body: FileCopy, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        file_id = self._decode_file_id(body.file_id, ip)

        with SessionLocal() as db:
            src = self._get_file_or_404(db, file_id, ip)
            self._check_file_access(db, src, user_id, ip, Capability.DOWNLOAD)
            # A másolat a forrás csoportjába kerül: oda csak tag írhat, egy közvetlen megosztás ehhez kevés.
            if src.scope == "group" and not access_control.is_group_member(db, src.group_id, user_id):
                raise PermissionDeniedError(message="You are not a member of this group.", extra={}, ip=ip)

            target_folder_id = self._resolve_target_folder(
                db, body.target_folder_id, src.scope, src.group_id, user_id, ip)

            self.check_quota(
                db, src.scope, user_id, src.group_id, src.size_bytes or 0, ip)

            new_file_id = uuid.uuid4()
            new_file = Files(
                id=new_file_id,
                original_name=src.original_name,
                mime_type=src.mime_type,
                size_bytes=src.size_bytes,
                owner_id=user_id,
                scope=src.scope,
                group_id=src.group_id,
                folder_id=target_folder_id,
            )
            db.add(new_file)
            db.flush()

            src_key = ObjectStorageClient.build_object_key(
                src.scope, src.owner_id, src.id, src.group_id)
            dst_key = ObjectStorageClient.build_object_key(
                src.scope, user_id, new_file_id, src.group_id)

            data = self.storage.download_bytes(src_key)
            self.storage.upload_bytes(
                dst_key, data, content_type=src.mime_type or "application/octet-stream")

            db.commit()

            original_name = new_file.original_name
            size_bytes = new_file.size_bytes

        self.audit.log_action(
            file_id=new_file_id, user_id=user_id, action="copy",
            ip_address=ip, metadata={"source_file_id": str(file_id)},
        )
        return {
            "file_id": self.file_id_codec.encode(new_file_id),
            "original_name": original_name,
            "size_bytes": size_bytes,
            "folder_id": body.target_folder_id,
        }
