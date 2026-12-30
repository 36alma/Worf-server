import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from core import logger
from core.errorhandel import BusinessRuleError, FileError
from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from schemas.IN.bearer import Bearer
from schemas.IN.folders import FolderCopy
from services.files import access_control
from services.files.access_control import Capability, MAX_FOLDER_DEPTH
from services.files.file_mutation_service import FileMutationService
from services.files.folder_service import FolderService
from services.files.image_service import (
    PROCESSING_TIMEOUT_SECONDS, ImageProcessingService, run_with_timeout,
)
from services.files.main import ObjectStorageClient


class FolderCopyService(FolderService):
    """Mappa teljes tartalmának független másolása.

    Minden almappa és fájl új adatbázis-rekordot és új tárhely-objektumot kap.
    A megosztások, nyilvános linkek és csillagozások nem öröklődnek. Ha bármelyik
    fájl másolása elbukik, sem félkész mappa, sem árva objektum nem marad.
    """

    def __init__(self) -> None:
        super().__init__()
        self.image_service = ImageProcessingService()

    def copy_folder(self, bearer: Bearer, body: FolderCopy, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        source_id = self._decode_folder_id(body.folder_id, ip)

        with SessionLocal() as db:
            source = self._get_folder_or_404(db, source_id, ip)
            self._check_copy_source(db, source, user_id, ip)
            levels = self._collect_live_levels(db, source, ip)
            target_id = self._resolve_copy_target(
                db, source, body.target_folder_id, len(levels), user_id, ip)

            source_files = db.query(Files).filter(
                Files.folder_id.in_([f.id for level in levels for f in level]),
                Files.deleted_at.is_(None),
                # méret nélkül a feltöltés nem zárult le: a tartalom nincs ellenőrizve (vagy nem is létezik)
                Files.size_bytes.is_not(None),
            ).all()
            total_bytes = sum(f.size_bytes or 0 for f in source_files)
            # A teljes részfára egyszerre, még az első tárhely-művelet előtt.
            FileMutationService.check_quota(
                db, source.scope, user_id, source.group_id, total_bytes, ip)

            id_map, new_levels = self._clone_folders(levels, target_id, user_id)
            new_root_id, name = id_map[source.id], source.name

            written_keys: list[str] = []
            try:
                new_files = [
                    self._clone_file(f, id_map, user_id, written_keys, ip) for f in source_files
                ]
                # Szintenként flush: a gyerek mappa csak a már beszúrt szülőre hivatkozhat.
                for level in new_levels:
                    db.add_all(level)
                    db.flush()
                db.add_all(new_files)
                db.commit()
            except Exception as exc:
                db.rollback()
                self._delete_written_objects(written_keys, ip)
                if isinstance(exc, HTTPException):
                    raise
                raise FileError(
                    message="Folder copy failed.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc),
                           "folder_id": str(source_id)},
                    ip=ip, client_message="Folder copy failed.")

        folder_count = sum(len(level) for level in new_levels)
        self.audit.log_action(
            folder_id=new_root_id, user_id=user_id, action="folder_copy", ip_address=ip,
            metadata={
                "source_folder_id": str(source_id),
                "folder_count": str(folder_count),
                "file_count": str(len(source_files)),
            },
        )
        return {
            "folder_id": self.folder_id_codec.encode(new_root_id),
            "name": name,
            "parent_folder_id": body.target_folder_id,
            "folder_count": folder_count,
            "file_count": len(source_files),
            "size_bytes": total_bytes,
        }

    # ------------------------------------------------------------------
    # Ellenőrzések
    # ------------------------------------------------------------------

    def _check_copy_source(
        self, db: Session, source: Folders, user_id: uuid.UUID, ip: str,
    ) -> None:
        """Ugyanaz a szabály, mint fájlmásolásnál. A jogkör öröklődik, ezért a gyökéren
        elég ellenőrizni: a teljes részfára érvényes."""
        self._check_folder_access(db, source, user_id, ip, Capability.DOWNLOAD)
        # A másolat a forrás csoportjába kerül: oda csak tag írhat, egy megosztás ehhez kevés.
        if source.scope == "group":
            self._check_group_membership(db, source.group_id, user_id, ip)

    @staticmethod
    def _depth_exceeded(ip: str) -> BusinessRuleError:
        return BusinessRuleError(
            message=f"Maximum folder nesting depth ({MAX_FOLDER_DEPTH}) exceeded.", extra={}, ip=ip)

    def _collect_live_levels(self, db: Session, root: Folders, ip: str) -> list[list[Folders]]:
        """A nem törölt részfa szintenként, a gyökérrel kezdve. Törölt mappa alá nem lép be.

        A `MAX_FOLDER_DEPTH`-nél mélyebb fát elutasítja, nem vágja le csendben."""
        levels = [[root]]
        while True:
            children = db.query(Folders).filter(
                Folders.parent_folder_id.in_([f.id for f in levels[-1]]),
                Folders.deleted_at.is_(None),
            ).all()
            if not children:
                return levels
            if len(levels) >= MAX_FOLDER_DEPTH:
                raise self._depth_exceeded(ip)
            levels.append(children)

    def _resolve_copy_target(
        self, db: Session, source: Folders, target_encoded: str | None, height: int,
        user_id: uuid.UUID, ip: str,
    ) -> uuid.UUID | None:
        """Cél mappa: ciklus, scope, jogkör és az eredmény mélységének ellenőrzése.
        `None` = gyökérszint."""
        if not target_encoded:
            return None

        target_id = self._decode_folder_id(target_encoded, ip)
        if self._is_within_subtree(db, source.id, target_id):
            raise BusinessRuleError(
                message="Cannot copy a folder into itself or one of its descendants.",
                extra={}, ip=ip)

        target = self._get_folder_or_404(db, target_id, ip)
        if target.scope != source.scope or target.group_id != source.group_id:
            raise BusinessRuleError(
                message="Target folder scope/group_id must match the source folder.", extra={}, ip=ip)
        self._check_folder_access(db, target, user_id, ip, Capability.UPLOAD)

        target_depth = len(access_control.get_folder_ancestors(db, target)) + 1
        if target_depth + height > MAX_FOLDER_DEPTH:
            raise self._depth_exceeded(ip)
        return target_id

    # ------------------------------------------------------------------
    # Másolás
    # ------------------------------------------------------------------

    @staticmethod
    def _clone_folders(
        levels: list[list[Folders]], target_id: uuid.UUID | None, user_id: uuid.UUID,
    ) -> tuple[dict[uuid.UUID, uuid.UUID], list[list[Folders]]]:
        """Visszaadja a régi->új azonosító-leképezést és az új mappasorokat szintenként."""
        id_map = {f.id: uuid.uuid4() for level in levels for f in level}
        new_levels = [[
            Folders(
                id=id_map[f.id],
                name=f.name,
                owner_id=user_id,
                scope=f.scope,
                group_id=f.group_id,
                # a gyökér szülője nincs a leképezésben: az a cél mappa alá kerül
                parent_folder_id=id_map.get(f.parent_folder_id, target_id) if f.parent_folder_id else target_id,
            ) for f in level
        ] for level in levels]
        return id_map, new_levels

    def _clone_file(
        self, src: Files, id_map: dict[uuid.UUID, uuid.UUID], user_id: uuid.UUID,
        written_keys: list[str], ip: str,
    ) -> Files:
        """Feltölti a másolat objektumait, és visszaadja a még be nem szúrt sorát."""
        assert src.folder_id is not None
        new_id = uuid.uuid4()
        src_key = ObjectStorageClient.build_object_key(
            src.scope, src.owner_id, src.id, src.group_id)
        dst_key = ObjectStorageClient.build_object_key(
            src.scope, user_id, new_id, src.group_id)

        # már a feltöltés előtt felvesszük: félbemaradt feltöltés után is takarítani kell
        written_keys.append(dst_key)
        self.storage.upload_bytes(
            dst_key, self.storage.download_bytes(src_key),
            content_type=src.mime_type or "application/octet-stream")

        new_file = Files(
            id=new_id,
            original_name=src.original_name,
            mime_type=src.mime_type,
            size_bytes=src.size_bytes,
            owner_id=user_id,
            scope=src.scope,
            group_id=src.group_id,
            folder_id=id_map[src.folder_id],
            width=src.width,
            height=src.height,
            thumbnail_status=src.thumbnail_status,
        )
        if src.thumbnail_status in ("ready", "pending"):
            self._clone_derivatives(src, new_file, dst_key, written_keys, ip)
        return new_file

    def _clone_derivatives(
        self, src: Files, new_file: Files, dst_key: str, written_keys: list[str], ip: str,
    ) -> None:
        """Saját thumbnail/preview a másolatnak. Ha a forrásé még készül, a másolatét
        itt generáljuk le. Hiba esetén - mint feltöltéskor - csak a státusz lesz
        'failed', a fájl másolása attól még sikeres."""
        thumb_key = ImageProcessingService.derived_object_key(new_file.id, "thumb")
        preview_key = ImageProcessingService.derived_object_key(new_file.id, "preview")
        written_keys.extend([thumb_key, preview_key])

        try:
            if src.thumbnail_status == "ready":
                for src_path, key in ((src.thumbnail_path, thumb_key), (src.preview_path, preview_key)):
                    if not src_path:
                        raise ValueError("Missing derivative path.")
                    self.storage.upload_bytes(
                        key, self.storage.download_bytes(src_path), content_type="image/webp")
            else:
                run_with_timeout(
                    self.image_service.process_upload, self.storage, dst_key, new_file.id,
                    timeout=PROCESSING_TIMEOUT_SECONDS)
        except Exception as exc:
            logger.error(
                ip, {"error_type": type(exc).__name__, "file_id": str(src.id), "error_message": str(exc)},
                "Thumbnail másolása sikertelen.")
            self._delete_written_objects([thumb_key, preview_key], ip)
            new_file.thumbnail_status = "failed"
            return

        new_file.thumbnail_status = "ready"
        new_file.thumbnail_path = thumb_key
        new_file.preview_path = preview_key

    def _delete_written_objects(self, keys: list[str], ip: str) -> None:
        for key in keys:
            try:
                self.storage.delete_object(key)
            except Exception as exc:
                logger.error(
                    ip, {"error_type": type(exc).__name__, "object_key": key, "error_message": str(exc)},
                    "Failed to delete object from storage")
