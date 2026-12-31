import uuid
from typing import Any

from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.files.file_stars import FileStarModel
from core.errorhandel import (
    AuthenticationError, ValidationError, RecordNotFoundError, PermissionDeniedError,
)
from schemas.IN.bearer import Bearer
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.files import access_control
from services.files.access_control import Capability


class StarService:
    """Per-user csillagozás fájlokra és mappákra (Drive-szerű "Csillagozott" nézet)."""

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()
        self.audit = FileAuditService()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def star_file(self, bearer: Bearer, file_id_encoded: str, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(
                Files.id == file_id, Files.deleted_at.is_(None)).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)
            if not access_control.has_file_capability(db, db_file, user_id, Capability.VIEW):
                raise PermissionDeniedError(message="Access denied.", extra={}, ip=ip)

            existing = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.file_id == file_id,
            ).first()
            if existing:
                raise ValidationError(message="File is already starred.", extra={}, ip=ip)

            db.add(FileStarModel(user_id=user_id, file_id=file_id))
            db.commit()

        self.audit.log_action(file_id=file_id, user_id=user_id, action="star", ip_address=ip)
        return {"status": "starred", "file_id": file_id_encoded, "is_starred": True}

    def unstar_file(self, bearer: Bearer, file_id_encoded: str, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            star = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.file_id == file_id,
            ).first()
            if not star:
                raise RecordNotFoundError(message="File is not starred.", extra={}, ip=ip)
            db.delete(star)
            db.commit()

        self.audit.log_action(file_id=file_id, user_id=user_id, action="unstar", ip_address=ip)
        return {"status": "unstarred", "file_id": file_id_encoded, "is_starred": False}

    def star_folder(self, bearer: Bearer, folder_id_encoded: str, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        try:
            folder_id = self.folder_id_codec.decode(folder_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            folder = db.query(Folders).filter(
                Folders.id == folder_id, Folders.deleted_at.is_(None)).first()
            if not folder:
                raise RecordNotFoundError(message="Folder not found.", extra={}, ip=ip)
            if not access_control.has_folder_capability(db, folder, user_id, Capability.VIEW):
                raise PermissionDeniedError(message="Access denied.", extra={}, ip=ip)

            existing = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.folder_id == folder_id,
            ).first()
            if existing:
                raise ValidationError(message="Folder is already starred.", extra={}, ip=ip)

            db.add(FileStarModel(user_id=user_id, folder_id=folder_id))
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_star", ip_address=ip)
        return {"status": "starred", "folder_id": folder_id_encoded, "is_starred": True}

    def unstar_folder(self, bearer: Bearer, folder_id_encoded: str, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        try:
            folder_id = self.folder_id_codec.decode(folder_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            star = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.folder_id == folder_id,
            ).first()
            if not star:
                raise RecordNotFoundError(message="Folder is not starred.", extra={}, ip=ip)
            db.delete(star)
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_unstar", ip_address=ip)
        return {"status": "unstarred", "folder_id": folder_id_encoded, "is_starred": False}

    def list_starred(self, bearer: Bearer, offset: int, limit: int, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        with SessionLocal() as db:
            file_base = (
                db.query(Files)
                .join(FileStarModel, FileStarModel.file_id == Files.id)
                .filter(
                    FileStarModel.user_id == user_id, Files.deleted_at.is_(None),
                    # A csillag nem jogosultság: ami már nem látható (pl. kilépés után), a listából is kimarad.
                    access_control.viewable_file_condition(user_id),
                )
            )
            folder_base = (
                db.query(Folders)
                .join(FileStarModel, FileStarModel.folder_id == Folders.id)
                .filter(
                    FileStarModel.user_id == user_id, Folders.deleted_at.is_(None),
                    Folders.id.in_(access_control.viewable_folder_ids(user_id)),
                )
            )

            file_total = file_base.count()
            folder_total = folder_base.count()

            files = file_base.order_by(Files.uploaded_at.desc()).offset(offset).limit(limit).all()
            folders = folder_base.order_by(Folders.name.asc()).offset(offset).limit(limit).all()

            shareable_files = access_control.shareable_file_ids(db, files, user_id)
            shareable_folders = access_control.shareable_among_folders(db, folders, user_id)

            file_items = [{
                "id": self.file_id_codec.encode(f.id),
                "original_name": f.original_name,
                "mime_type": f.mime_type,
                "size_bytes": f.size_bytes,
                "scope": f.scope,
                "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else "",
                "is_owner": f.owner_id == user_id,
                "folder_id": self.folder_id_codec.encode(f.folder_id) if f.folder_id else None,
                "is_starred": True,
                "can_share": f.id in shareable_files,
            } for f in files]

            folder_items = [{
                "id": self.folder_id_codec.encode(f.id),
                "name": f.name,
                "scope": f.scope,
                "created_at": f.created_at.isoformat(),
                "is_owner": f.owner_id == user_id,
                "is_starred": True,
                "can_share": f.id in shareable_folders,
            } for f in folders]

            return {
                "files": file_items,
                "folders": folder_items,
                "file_total": file_total,
                "folder_total": folder_total,
                "offset": offset,
                "limit": limit,
            }
