import datetime
import uuid
from typing import Any

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from core.errorhandel import AuthenticationError, ValidationError, RecordNotFoundError, PermissionDeniedError, BusinessRuleError, InvalidTokenError
from core.logger import logger
from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.files.file_group_shares import FileGroupSharesModel
from models.files.file_stars import FileStarModel
from models.group.group_members_models import GroupMembers
from models.user.user_model import User
from models.group.groups_model import Groups
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, FileDownload,
    FileMetadata, FileDelete, FileList,
)
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient, MAX_FILE_SIZE_BYTES, ALLOWED_MIME_TYPES, magic
from services.files.object_cleanup import delete_derived_objects, delete_file_objects
from services.files.image_service import (
    ImageProcessingService,
    IMAGE_MIME_TYPES,
    MAX_IMAGE_UPLOAD_BYTES,
    PROCESSING_TIMEOUT_SECONDS,
    THUMBNAIL_MAX_ATTEMPTS,
    THUMBNAIL_RETRY_BATCH_SIZE,
    THUMBNAIL_RETRY_DELAYS,
    run_with_timeout,
)
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.files.audit_service import FileAuditService
from services.files.token_service import DownloadTokenService
from services.files import access_control
from services.files.access_control import Capability
from services.group.utils.get.group_id import GroupID


class FileUploadService:

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()
        self.group_id_codec = GroupID()
        self.audit = FileAuditService()
        self.image_service = ImageProcessingService()

    @staticmethod
    def _resolve_user(
        bearer: Bearer | None, ip: str, user_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        # MCP tool hívásoknál nincs nyers JWT (a BearerAuthASGIMiddleware már
        # validálta a tokent és feloldotta a user_id-t) - ilyenkor a hívó egy
        # már validált user_id-t ad át, és a bearer-alapú útvonal kimarad.
        if user_id is not None:
            return user_id
        if bearer is None or not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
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
            raise PermissionDeniedError(message="You are not a member of this group.", extra={}, ip=ip)

    @staticmethod
    def _check_file_access(
        file: Files,
        user_id: uuid.UUID,
        db: Session,
        ip: str,
        capability: Capability = Capability.VIEW,
    ) -> None:
        """
        Ellenőrzi, hogy a felhasználó rendelkezik-e a kért jogkörrel a fájlon.

        A jogkör-számítás (tulajdonos / csoport-tagság / közvetlen megosztás /
        mappából örökölt megosztás) az `access_control` modulban van - lásd ott
        a részletes algoritmust. SECURITY: ez korábban jogkör-vak volt (bármelyik
        csoporttag törölhetett/szerkeszthetett egy group-scope fájlt, nem csak a
        tulajdonos) - a jogkör-tudatos ellenőrzés ezt szándékosan szigorítja.
        """
        effective = access_control.file_effective_capabilities(db, file, user_id)
        if capability not in effective:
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
        """Feloldja és ellenőrzi a feltöltés célmappáját (ha van megadva).

        A célmappa scope/group_id-jének meg kell egyeznie a fájléval - ez zárja ki,
        hogy egy "private" ágba "group" scope-ú fájl kerüljön öröklés útján. A
        feltöltéshez UPLOAD jogkör szükséges a célmappán.
        """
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

    def _initiate_group_upload(
        self,
        body: UploadStart,
        user_id: uuid.UUID,
        ip: str,
    ) -> uuid.UUID:
        if not body.group_id:
            raise ValidationError(message="group_id is required for group scope.", extra={}, ip=ip)
        group_id = self.group_id_codec.decode(body.group_id)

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
                raise ValidationError(message="Group not found.", extra={}, ip=ip)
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
            folder_id = self._resolve_target_folder(
                db, body.folder_id, scope, group_id, user_id, ip)

            db_file = Files(
                id=file_id,
                original_name=body.filename,
                mime_type=body.mime_type,
                owner_id=user_id,
                scope=scope,
                group_id=group_id,
                folder_id=folder_id,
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
            "folder_id": self.folder_id_codec.encode(folder_id) if folder_id else None,
            "expires_in": 3600,
        }

    def complete_upload(  # noqa: C901
        self,
        bearer: Bearer,
        body: UploadComplete,
        ip: str,
        background_tasks: BackgroundTasks | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip, capability=Capability.EDIT)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )

            try:
                meta = self.storage.get_object_metadata(object_key)
            except Exception as exc:
                logger.debug(ip, {"error_type": type(exc).__name__, "object_key": str(object_key), "error_message": str(exc)}, "A feltöltött objektum metaadatai nem olvashatók.")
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
                delete_file_objects(self.storage, db_file, ip)
                db.delete(db_file)
                db.commit()
                raise HTTPException(status_code=415, detail="File type not allowed.")

            db_file.size_bytes = meta["size"]
            db_file.mime_type = detected_mime

            # Kép-fájloknál PIL-alapú validáció (nem a Content-Type/kiterjesztés
            # alapján) - ha érvénytelen, az egész feltöltést elutasítjuk, ahogy a
            # fenti MIME-ellenőrzés is teszi (objektum + rekord törlése).
            is_image = detected_mime in IMAGE_MIME_TYPES
            if is_image:
                if meta["size"] > MAX_IMAGE_UPLOAD_BYTES:
                    delete_file_objects(self.storage, db_file, ip)
                    db.delete(db_file)
                    db.commit()
                    raise HTTPException(status_code=413, detail="Image too large.")

                image_bytes = self.storage.download_bytes(object_key)
                try:
                    _, width, height = self.image_service.validate_image(image_bytes)
                except HTTPException:
                    delete_file_objects(self.storage, db_file, ip)
                    db.delete(db_file)
                    db.commit()
                    raise

                db_file.width = width
                db_file.height = height
                db_file.thumbnail_status = "pending"
                db_file.thumbnail_attempts = 1
                db_file.thumbnail_attempted_at = datetime.datetime.now()

            db.commit()

            # a session bezárása előtt kiolvassuk az attribútumokat,
            # különben a db_file detached állapotba kerül és DetachedInstanceError-t dob
            original_name = db_file.original_name
            mime_type = db_file.mime_type
            size_bytes = db_file.size_bytes

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="upload",
            ip_address=ip,
            metadata={"status": "completed", "size_bytes": str(meta["size"])},
        )

        if is_image:
            if background_tasks is not None:
                background_tasks.add_task(self._generate_thumbnails_task, file_id, object_key)
            else:
                # Nincs BackgroundTasks (pl. közvetlen service-hívás tesztben) -
                # szinkron futtatás timeout-védelemmel, hogy legalább ne maradjon
                # örökre 'pending' állapotban.
                self._generate_thumbnails_task(file_id, object_key)

        return {
            "file_id": body.file_id,
            "original_name": original_name,
            "mime_type": mime_type or "",
            "size_bytes": size_bytes or 0,
        }

    def _generate_thumbnails_task(self, file_id: uuid.UUID, object_key: str) -> None:
        """Háttérfeladat: thumbnail/preview generálás timeout-védelemmel.

        Hiba (sérült fájl, nem támogatott al-típus, timeout) esetén a
        thumbnail_status 'failed'-re áll, de az eredeti feltöltött fájlt NEM
        töröljük - a felhasználó továbbra is le tudja tölteni/megnyitni.
        """
        try:
            result = run_with_timeout(
                self.image_service.process_upload,
                self.storage,
                object_key,
                file_id,
                timeout=PROCESSING_TIMEOUT_SECONDS,
            )
            status = "ready"
        except Exception as exc:
            logger.error(False, {"error_type": type(exc).__name__, "file_id": str(file_id), "error_message": str(exc)}, "Thumbnail generálás sikertelen.")
            result = None
            status = "failed"

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                # generálás közben véglegesen törölték: a most feltöltött képek ne maradjanak árván
                delete_derived_objects(self.storage, file_id, False)
                return
            db_file.thumbnail_status = status
            if result:
                db_file.thumbnail_path = result["thumbnail_path"]
                db_file.preview_path = result["preview_path"]
            db.commit()

    def retry_thumbnails(self, limit: int = THUMBNAIL_RETRY_BATCH_SIZE) -> int:
        """Újrapróbálja a sikertelen vagy félbemaradt ('pending'-ben ragadt)
        thumbnail generálásokat. Visszaadja az újrapróbált fájlok számát."""
        self._give_up_stale_thumbnails()
        retried = 0
        while retried < limit:
            claimed = self._claim_thumbnail_retry()
            if claimed is None:
                break
            self._generate_thumbnails_task(*claimed)
            retried += 1
        return retried

    def _claim_thumbnail_retry(self) -> tuple[uuid.UUID, str] | None:
        """Lefoglal egy esedékes fájlt. A próbálkozást még a generálás ELŐTT
        számoljuk, így a folyamatot leállító fájl sem pörög a végtelenségig."""
        now = datetime.datetime.now()
        due = or_(
            Files.thumbnail_attempted_at.is_(None),
            *[
                and_(Files.thumbnail_attempts == attempts, Files.thumbnail_attempted_at <= now - delay)
                for attempts, delay in enumerate(THUMBNAIL_RETRY_DELAYS, start=1)
            ],
        )
        with SessionLocal() as db:
            db_file = db.query(Files).filter(
                Files.deleted_at.is_(None),
                Files.thumbnail_status.in_(("failed", "pending")),
                Files.thumbnail_attempts < THUMBNAIL_MAX_ATTEMPTS,
                due,
            ).order_by(Files.thumbnail_attempted_at).with_for_update(skip_locked=True).first()
            if not db_file:
                return None
            db_file.thumbnail_status = "pending"
            db_file.thumbnail_attempts += 1
            db_file.thumbnail_attempted_at = now
            claimed = (db_file.id, ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, db_file.id, db_file.group_id))
            db.commit()
        return claimed

    @staticmethod
    def _give_up_stale_thumbnails() -> None:
        """Az utolsó próbálkozás közben megszakadt generálás ne maradjon örökre 'pending'."""
        cutoff = datetime.datetime.now() - THUMBNAIL_RETRY_DELAYS[0]
        with SessionLocal() as db:
            db.query(Files).filter(
                Files.thumbnail_status == "pending",
                Files.thumbnail_attempts >= THUMBNAIL_MAX_ATTEMPTS,
                Files.thumbnail_attempted_at <= cutoff,
            ).update({Files.thumbnail_status: "failed"}, synchronize_session=False)
            db.commit()

    def get_image_derivative(
        self,
        file_id_encoded: str,
        kind: str,
        user_id: uuid.UUID,
        ip: str,
    ) -> dict[str, Any]:
        """kind: 'thumbnail' vagy 'preview'. Visszaadja a kész derivált
        bájtjait, vagy jelzi, ha még feldolgozás alatt van / sikertelen volt."""
        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(
                Files.id == file_id, Files.deleted_at.is_(None)).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip, capability=Capability.VIEW)

            status = db_file.thumbnail_status
            path = db_file.thumbnail_path if kind == "thumbnail" else db_file.preview_path

        if status != "ready" or not path:
            return {"ready": False, "status": status or "none"}

        data = self.storage.download_bytes(path)
        return {"ready": True, "data": data}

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
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip, capability=Capability.DOWNLOAD)

            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, file_id, db_file.group_id
            )
            _filename = db_file.original_name
            _mime_type = db_file.mime_type
        # Generate a Redis-based download token instead of returning presigned URL directly
        token_service = DownloadTokenService()
        token = token_service.create_download_token(
            object_key=object_key,
            file_id=str(file_id),
            user_id=str(user_id),
            ip=ip,
            filename=_filename,
            mime_type=_mime_type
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
            raise InvalidTokenError(message="Invalid or expired download token.", extra={}, ip=ip)
        return presigned_url

    def get_file_metadata(
        self,
        bearer: Bearer | None,
        body: FileMetadata,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip, capability=Capability.VIEW)

            uploaded_at = db_file.uploaded_at
            ts = uploaded_at.isoformat() if uploaded_at else ""

            is_starred = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.file_id == file_id,
            ).first() is not None

            return {
                "file_id": body.file_id,
                "original_name": db_file.original_name,
                "mime_type": db_file.mime_type,
                "size_bytes": db_file.size_bytes,
                "uploaded_at": ts,
                "scope": db_file.scope,
                "is_owner": db_file.owner_id == user_id,
                "folder_id": self.folder_id_codec.encode(db_file.folder_id) if db_file.folder_id else None,
                "thumbnail_status": db_file.thumbnail_status,
                "width": db_file.width,
                "height": db_file.height,
                "is_starred": is_starred,
                "can_share": Capability.SHARE in access_control.file_effective_capabilities(db, db_file, user_id),
            }

    def delete_file(
        self,
        bearer: Bearer | None,
        body: FileDelete,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(body.file_id)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            # SECURITY: Check ownership/access (IDOR fix)
            self._check_file_access(db_file, user_id, db, ip, capability=Capability.DELETE)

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

    def list_files(
        self,
        bearer: Bearer | None,
        body: FileList,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        user_id = self._resolve_user(bearer, ip, user_id)

        with SessionLocal() as db:
            if body.scope == "group":
                if not body.group_id:
                    raise ValidationError(message="group_id is required for group scope.", extra={}, ip=ip)
                group_id = self.group_id_codec.decode(body.group_id)

                self._check_group_membership(db, group_id, user_id, ip)

                shared_file_ids = db.query(FileGroupSharesModel.file_id).filter(
                    FileGroupSharesModel.group_id == group_id,
                ).subquery()

                base = db.query(Files).filter(
                    Files.deleted_at.is_(None),
                    or_(
                        and_(Files.scope == "group", Files.group_id == group_id),
                        Files.id.in_(shared_file_ids),  # pyright: ignore[reportArgumentType]
                    ),
                )
            else:
                base = db.query(Files).filter(
                    Files.owner_id == user_id,
                    Files.scope == "private",
                    Files.deleted_at.is_(None),
                )

            if body.folder_id:
                try:
                    folder_id = self.folder_id_codec.decode(body.folder_id)
                except Exception:
                    raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)
                base = base.filter(Files.folder_id == folder_id)

            total = base.count()

            rows = (
                base
                .order_by(Files.uploaded_at.desc())
                .offset(body.offset)
                .limit(body.limit)
                .all()
            )

            starred_ids: set[uuid.UUID] = set()
            if rows:
                starred_ids = {
                    r[0] for r in db.query(FileStarModel.file_id).filter(
                        FileStarModel.user_id == user_id,
                        FileStarModel.file_id.in_([f.id for f in rows]),
                    ).all()
                }

            shareable_ids = access_control.shareable_file_ids(db, rows, user_id)

            items: list[dict[str, Any]] = []
            for f in rows:
                uploaded_at = f.uploaded_at
                items.append({
                    "id": self.file_id_codec.encode(f.id),
                    "original_name": f.original_name,
                    "mime_type": f.mime_type,
                    "size_bytes": f.size_bytes,
                    "scope": f.scope,
                    "uploaded_at": uploaded_at.isoformat() if uploaded_at else "",
                    "is_owner": f.owner_id == user_id,
                    "folder_id": self.folder_id_codec.encode(f.folder_id) if f.folder_id else None,
                    "is_starred": f.id in starred_ids,
                    "can_share": f.id in shareable_ids,
                })

            return items, total
