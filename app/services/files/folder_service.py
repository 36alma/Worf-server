from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
import uuid
from typing import Any

from sqlalchemy import true
from sqlalchemy.orm import Session

from core.errorhandel import (
    AuthenticationError, ValidationError, RecordNotFoundError,
    PermissionDeniedError, BusinessRuleError,
)
from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.files.folder_shares import FolderSharesModel
from models.files.folder_group_shares import FolderGroupSharesModel
from models.files.file_stars import FileStarModel
from models.group.group_members_models import GroupMembers
from models.group.groups_model import Groups
from models.user.user_model import User
from schemas.IN.bearer import Bearer
from schemas.IN.folders import (
    FolderCreate, FolderRename, FolderMove, FolderMetadataRequest, FolderList,
    FolderDelete,
)
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient
from services.files.object_cleanup import delete_file_objects
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.files import access_control
from services.files.access_control import Capability, MAX_FOLDER_DEPTH
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID


class FolderService:

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        self.folder_id_codec = FolderID()
        self.file_id_codec = FileID()
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()
        self.audit = FileAuditService()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def _decode_folder_id(self, encoded: str, ip: str) -> uuid.UUID:
        try:
            return self.folder_id_codec.decode(encoded)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

    @staticmethod
    def _parse_expiration(expiration_date: str | None, ip: str) -> datetime.datetime | None:
        if not expiration_date:
            return None
        try:
            return datetime.datetime.fromisoformat(expiration_date)
        except ValueError:
            raise ValidationError(message="Invalid expiration_date format.", extra={}, ip=ip)

    @staticmethod
    def _get_folder_or_404(
        db: Session, folder_id: uuid.UUID, ip: str, include_deleted: bool = False,
    ) -> Folders:
        query = db.query(Folders).filter(Folders.id == folder_id)
        if not include_deleted:
            query = query.filter(Folders.deleted_at.is_(None))
        folder = query.first()
        if not folder:
            raise RecordNotFoundError(message="Folder not found.", extra={}, ip=ip)
        return folder

    @staticmethod
    def _check_folder_access(
        db: Session, folder: Folders, user_id: uuid.UUID, ip: str, capability: Capability,
    ) -> None:
        if not access_control.has_folder_capability(db, folder, user_id, capability):
            raise PermissionDeniedError(message="Access denied.", extra={}, ip=ip)

    @staticmethod
    def _check_group_membership(
        db: Session, group_id: uuid.UUID | None, user_id: uuid.UUID, ip: str,
    ) -> None:
        if not group_id:
            return
        membership = db.query(GroupMembers).filter(
            GroupMembers.group_id == group_id,
            GroupMembers.user_id == user_id,
        ).first()
        if not membership:
            raise PermissionDeniedError(message="You are not a member of this group.", extra={}, ip=ip)

    def _collect_descendant_levels(
        self, db: Session, root_folder_id: uuid.UUID,
    ) -> list[list[uuid.UUID]]:
        """BFS a mappafán lefelé, szintenként, a gyökeret is beleértve (a kukában lévőkkel együtt).

        `MAX_FOLDER_DEPTH`-nél levágva - defenzív véghatár, a valós mélységet
        létrehozáskor/áthelyezéskor korlátozzuk (`_validate_parent`).
        """
        levels: list[list[uuid.UUID]] = [[root_folder_id]]
        seen: set[uuid.UUID] = {root_folder_id}
        while len(levels) <= MAX_FOLDER_DEPTH:
            children = db.query(Folders.id).filter(
                Folders.parent_folder_id.in_(levels[-1]),
            ).all()
            frontier = [c[0] for c in children if c[0] not in seen]
            if not frontier:
                break
            seen.update(frontier)
            levels.append(frontier)
        return levels

    def _collect_descendant_folder_ids(
        self, db: Session, root_folder_id: uuid.UUID,
    ) -> list[uuid.UUID]:
        return [i for level in self._collect_descendant_levels(db, root_folder_id) for i in level]

    def _is_within_subtree(
        self, db: Session, root_id: uuid.UUID, candidate_id: uuid.UUID,
    ) -> bool:
        """Igaz, ha `candidate_id` a `root_id` alá tartozó (rész)fában van,
        magát `root_id`-t is beleértve - áthelyezéskor ciklus-ellenőrzéshez."""
        return candidate_id in self._collect_descendant_folder_ids(db, root_id)

    def _validate_parent(
        self, db: Session, parent: Folders, scope: str, group_id: uuid.UUID | None,
        user_id: uuid.UUID, ip: str, height: int = 1,
    ) -> None:
        """`height`: a szülő alá kerülő részfa szintjeinek száma (új mappánál 1)."""
        if parent.scope != scope or parent.group_id != group_id:
            raise BusinessRuleError(
                message="Subfolder scope/group_id must match its parent folder.", extra={}, ip=ip)
        ancestors = access_control.get_folder_ancestors(db, parent)
        if len(ancestors) + 1 + height > MAX_FOLDER_DEPTH:
            raise BusinessRuleError(
                message=f"Maximum folder nesting depth ({MAX_FOLDER_DEPTH}) exceeded.", extra={}, ip=ip)
        self._check_folder_access(db, parent, user_id, ip, Capability.UPLOAD)

    @staticmethod
    def _assert_can_manage_folder_share(
        db: Session, folder: Folders, user_id: uuid.UUID, ip: str,
        requested_flags: dict[str, bool] | None = None,
    ) -> None:
        if access_control.owns(db, folder, user_id):
            return
        effective = access_control.folder_effective_capabilities(db, folder, user_id)
        if requested_flags is not None:
            access_control.assert_can_delegate(effective, requested_flags, ip)
        elif Capability.SHARE not in effective:
            raise PermissionDeniedError(
                message="You do not have permission to manage sharing for this folder.", extra={}, ip=ip)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def create_folder(self, bearer: Bearer, body: FolderCreate, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        scope = body.scope
        group_id: uuid.UUID | None = None
        if scope == "group":
            if not body.group_id:
                raise ValidationError(message="group_id is required for group scope.", extra={}, ip=ip)
            group_id = self.group_id_codec.decode(body.group_id)

        with SessionLocal() as db:
            if scope == "group":
                self._check_group_membership(db, group_id, user_id, ip)

            parent_id: uuid.UUID | None = None
            if body.parent_folder_id:
                parent_id = self._decode_folder_id(body.parent_folder_id, ip)
                parent = self._get_folder_or_404(db, parent_id, ip)
                self._validate_parent(db, parent, scope, group_id, user_id, ip)

            folder = Folders(
                name=body.name,
                owner_id=user_id,
                scope=scope,
                group_id=group_id,
                parent_folder_id=parent_id,
            )
            db.add(folder)
            db.commit()
            db.refresh(folder)

            result = {
                "folder_id": self.folder_id_codec.encode(folder.id),
                "name": folder.name,
                "scope": folder.scope,
                "parent_folder_id": body.parent_folder_id,
                "created_at": folder.created_at.isoformat(),
            }
            folder_id = folder.id

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_create",
            ip_address=ip, metadata={"name": body.name, "scope": scope},
        )
        return result

    def rename_folder(self, bearer: Bearer, body: FolderRename, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(body.folder_id, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._check_folder_access(db, folder, user_id, ip, Capability.EDIT)
            folder.name = body.name
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_rename",
            ip_address=ip, metadata={"name": body.name},
        )
        return {"folder_id": body.folder_id, "name": body.name}

    def move_folder(self, bearer: Bearer, body: FolderMove, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(body.folder_id, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._check_folder_access(db, folder, user_id, ip, Capability.EDIT)

            new_parent_id: uuid.UUID | None = None
            if body.new_parent_folder_id:
                new_parent_id = self._decode_folder_id(body.new_parent_folder_id, ip)
                if self._is_within_subtree(db, folder.id, new_parent_id):
                    raise BusinessRuleError(
                        message="Cannot move a folder into itself or one of its descendants.",
                        extra={}, ip=ip)
                new_parent = self._get_folder_or_404(db, new_parent_id, ip)
                # A kukában lévő almappák is számítanak: visszaállítva ugyanott jelennek meg.
                height = len(self._collect_descendant_levels(db, folder.id))
                self._validate_parent(
                    db, new_parent, folder.scope, folder.group_id, user_id, ip, height)

            folder.parent_folder_id = new_parent_id
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_move",
            ip_address=ip, metadata={"new_parent_folder_id": body.new_parent_folder_id},
        )
        return {"folder_id": body.folder_id, "parent_folder_id": body.new_parent_folder_id}

    def get_folder_metadata(
        self, bearer: Bearer, body: FolderMetadataRequest, ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(body.folder_id, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._check_folder_access(db, folder, user_id, ip, Capability.VIEW)

            is_starred = db.query(FileStarModel).filter(
                FileStarModel.user_id == user_id, FileStarModel.folder_id == folder_id,
            ).first() is not None

            return {
                "folder_id": body.folder_id,
                "name": folder.name,
                "scope": folder.scope,
                "is_owner": folder.owner_id == user_id,
                "can_share": Capability.SHARE in access_control.folder_effective_capabilities(db, folder, user_id),
                "parent_folder_id": (
                    self.folder_id_codec.encode(folder.parent_folder_id)
                    if folder.parent_folder_id else None
                ),
                "created_at": folder.created_at.isoformat(),
                "is_starred": is_starred,
            }

    def list_folder_contents(self, bearer: Bearer, body: FolderList, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        with SessionLocal() as db:
            parent_folder_id: uuid.UUID | None = None
            if body.folder_id:
                parent_folder_id = self._decode_folder_id(body.folder_id, ip)
                folder = self._get_folder_or_404(db, parent_folder_id, ip)
                self._check_folder_access(db, folder, user_id, ip, Capability.VIEW)
                scope = folder.scope
                group_id = folder.group_id
            else:
                scope = body.scope
                group_id = None
                if scope == "group":
                    if not body.group_id:
                        raise ValidationError(
                            message="group_id is required for group scope.", extra={}, ip=ip)
                    group_id = self.group_id_codec.decode(body.group_id)
                    self._check_group_membership(db, group_id, user_id, ip)

            if scope == "group":
                subfolder_base = db.query(Folders).filter(
                    Folders.deleted_at.is_(None),
                    Folders.scope == "group",
                    Folders.group_id == group_id,
                    Folders.parent_folder_id == parent_folder_id,
                )
                file_base = db.query(Files).filter(
                    Files.deleted_at.is_(None),
                    Files.scope == "group",
                    Files.group_id == group_id,
                    Files.folder_id == parent_folder_id,
                )
            else:
                # A gyökér a saját elemeké. Mappán belül a fenti VIEW-ellenőrzés dönt (a jog öröklődik a
                # tartalomra), így a megosztott mappa címzettje is látja, ami benne van.
                at_root = parent_folder_id is None
                subfolder_base = db.query(Folders).filter(
                    Folders.owner_id == user_id if at_root else true(),
                    Folders.scope == "private",
                    Folders.deleted_at.is_(None),
                    Folders.parent_folder_id == parent_folder_id,
                )
                file_base = db.query(Files).filter(
                    Files.owner_id == user_id if at_root else true(),
                    Files.scope == "private",
                    Files.deleted_at.is_(None),
                    Files.folder_id == parent_folder_id,
                )

            subfolder_total = subfolder_base.count()
            file_total = file_base.count()

            subfolders = (
                subfolder_base.order_by(Folders.name.asc())
                .offset(body.offset).limit(body.limit).all()
            )
            files = (
                file_base.order_by(Files.uploaded_at.desc())
                .offset(body.offset).limit(body.limit).all()
            )

            starred_folder_ids: set[uuid.UUID] = set()
            if subfolders:
                starred_folder_ids = {
                    r[0] for r in db.query(FileStarModel.folder_id).filter(
                        FileStarModel.user_id == user_id,
                        FileStarModel.folder_id.in_([f.id for f in subfolders]),
                    ).all()
                }
            starred_file_ids: set[uuid.UUID] = set()
            if files:
                starred_file_ids = {
                    r[0] for r in db.query(FileStarModel.file_id).filter(
                        FileStarModel.user_id == user_id,
                        FileStarModel.file_id.in_([f.id for f in files]),
                    ).all()
                }

            shareable_folders = access_control.shareable_among_folders(db, subfolders, user_id)
            shareable_files = access_control.shareable_file_ids(db, files, user_id)

            subfolder_items = [{
                "id": self.folder_id_codec.encode(f.id),
                "name": f.name,
                "scope": f.scope,
                "created_at": f.created_at.isoformat(),
                "is_owner": f.owner_id == user_id,
                "is_starred": f.id in starred_folder_ids,
                "can_share": f.id in shareable_folders,
            } for f in subfolders]

            file_items = [{
                "id": self.file_id_codec.encode(f.id),
                "original_name": f.original_name,
                "mime_type": f.mime_type,
                "size_bytes": f.size_bytes,
                "scope": f.scope,
                "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else "",
                "is_owner": f.owner_id == user_id,
                "folder_id": self.folder_id_codec.encode(f.folder_id) if f.folder_id else None,
                "is_starred": f.id in starred_file_ids,
                "can_share": f.id in shareable_files,
            } for f in files]

            return {
                "folder_id": body.folder_id,
                "subfolders": subfolder_items,
                "files": file_items,
                "subfolder_total": subfolder_total,
                "file_total": file_total,
                "offset": body.offset,
                "limit": body.limit,
            }

    def delete_folder(self, bearer: Bearer, body: FolderDelete, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(body.folder_id, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._check_folder_access(db, folder, user_id, ip, Capability.DELETE)

            folder_ids = self._collect_descendant_folder_ids(db, folder_id)
            now = datetime.datetime.now()

            db.query(Folders).filter(
                Folders.id.in_(folder_ids), Folders.deleted_at.is_(None),
            ).update({"deleted_at": now}, synchronize_session=False)
            db.query(Files).filter(
                Files.folder_id.in_(folder_ids), Files.deleted_at.is_(None),
            ).update({"deleted_at": now}, synchronize_session=False)
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_delete", ip_address=ip,
        )
        return {"folder_id": body.folder_id, "message": "Folder moved to trash."}

    # ------------------------------------------------------------------
    # Trash
    # ------------------------------------------------------------------

    def get_folder_trash(
        self, user_id: uuid.UUID, offset: int = 0, limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        with SessionLocal() as db:
            base = db.query(Folders).filter(
                access_control.owned_condition(Folders, user_id),
                Folders.deleted_at.is_not(None),
            )
            total = base.count()
            rows = base.order_by(Folders.deleted_at.desc()).offset(offset).limit(limit).all()

            items = [{
                "id": self.folder_id_codec.encode(f.id),
                "name": f.name,
                "scope": f.scope,
                "deleted_at": f.deleted_at.isoformat() if f.deleted_at else None,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            } for f in rows]
            return items, total

    def restore_folder(self, folder_id: uuid.UUID, user_id: uuid.UUID, ip: str) -> dict[str, Any]:
        """Csak az adott mappasort állítja vissza - a korábban vele együtt
        (kaszkádoltan) törölt tartalom NEM áll vissza automatikusan, azt
        külön-külön kell visszaállítani a kukából."""
        with SessionLocal() as db:
            folder = db.query(Folders).filter(
                Folders.id == folder_id,
                access_control.owned_condition(Folders, user_id),
                Folders.deleted_at.is_not(None),
            ).first()
            if not folder:
                raise RecordNotFoundError(message="Folder not found in trash.", extra={}, ip=ip)

            folder.deleted_at = None
            db.commit()
            name = folder.name

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_restore", ip_address=ip,
        )
        return {"id": str(folder_id), "name": name, "deleted_at": None}

    def permanent_delete_folder(self, folder_id: uuid.UUID, user_id: uuid.UUID, ip: str) -> None:
        """Rekurzív végleges törlés: minden leszármazott fájl S3-objektuma és
        DB-sora, majd minden leszármazott (és maga a) mappasor.

        A fájlsorokat explicit `db.flush()`-sal töröljük a mappák tömeges
        törlése ELŐTT, mert a `SessionLocal` `autoflush=False`-sal van
        konfigurálva - enélkül a `files.folder_id` RESTRICT megszorítás
        elutasítaná a mappák törlését, amíg a fájlsorok még léteznek.
        """
        with SessionLocal() as db:
            folder = db.query(Folders).filter(
                Folders.id == folder_id,
                access_control.owned_condition(Folders, user_id),
            ).first()
            if not folder:
                raise RecordNotFoundError(message="Folder not found.", extra={}, ip=ip)

            folder_ids = self._collect_descendant_folder_ids(db, folder_id)

            descendant_files = db.query(Files).filter(Files.folder_id.in_(folder_ids)).all()
            for f in descendant_files:
                delete_file_objects(self.storage, f, ip)
                db.delete(f)

            db.flush()
            db.query(Folders).filter(Folders.id.in_(folder_ids)).delete(synchronize_session=False)
            audit.record_defensive(db, AuditAction.FOLDER_PURGED, actor=user_id, target_type="folder",
                                   target_id=folder_id, details={"count": len(descendant_files)})
            db.commit()

        self.audit.log_action(
            folder_id=None, user_id=user_id, action="folder_permanent_delete", ip_address=ip,
            metadata={"folder_id": str(folder_id)},
        )

    # ------------------------------------------------------------------
    # Sharing - per user
    # ------------------------------------------------------------------

    def share_folder_with_user(
        self, bearer: Bearer, folder_id_encoded: str, target_user_id_raw: str, ip: str,
        can_view: bool = True, can_download: bool = True, can_upload: bool = False,
        can_edit: bool = False, can_delete: bool = False, can_share: bool = False,
        expiration_date: str | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        try:
            target_user_id = self.user_id_codec.decode(target_user_id_raw)
        except Exception:
            raise ValidationError(message="Invalid target_user_id format.", extra={}, ip=ip)

        expires_at = self._parse_expiration(expiration_date, ip)
        requested_flags = {
            Capability.VIEW.value: can_view,
            Capability.DOWNLOAD.value: can_download,
            Capability.UPLOAD.value: can_upload,
            Capability.EDIT.value: can_edit,
            Capability.DELETE.value: can_delete,
            Capability.SHARE.value: can_share,
        }

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip, requested_flags)

            target_user = db.query(User).filter(User.id == target_user_id).first()
            if not target_user:
                raise RecordNotFoundError(message="User not found.", extra={}, ip=ip)

            existing = db.query(FolderSharesModel).filter(
                FolderSharesModel.folder_id == folder_id,
                FolderSharesModel.shared_with_user_id == target_user_id,
            ).first()
            if existing:
                raise ValidationError(message="Folder is already shared with this user.", extra={}, ip=ip)

            share = FolderSharesModel(
                folder_id=folder_id,
                shared_with_user_id=target_user_id,
                shared_by_user_id=user_id,
                can_view=can_view, can_download=can_download, can_upload=can_upload,
                can_edit=can_edit, can_delete=can_delete, can_share=can_share,
                expiration_date=expires_at,
            )
            db.add(share)
            audit.record(db, AuditAction.SHARE_GRANTED, target=target_user_id,
                         details={"resource_type": "folder", "resource_id": str(folder_id)})
            db.commit()
            db.refresh(share)

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_share_user",
            ip_address=ip, metadata={"target_user_id": str(target_user_id)},
        )
        return {
            "folder_id": folder_id_encoded, "target_user_id": target_user_id_raw,
            "can_view": share.can_view, "can_download": share.can_download,
            "can_upload": share.can_upload, "can_edit": share.can_edit,
            "can_delete": share.can_delete, "can_share": share.can_share,
            "shared_at": share.shared_at.isoformat(),
            "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
        }

    def revoke_folder_user_share(
        self, bearer: Bearer, folder_id_encoded: str, target_user_id_raw: str, ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        try:
            target_user_id = self.user_id_codec.decode(target_user_id_raw)
        except Exception:
            raise ValidationError(message="Invalid target_user_id format.", extra={}, ip=ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip)

            share = db.query(FolderSharesModel).filter(
                FolderSharesModel.folder_id == folder_id,
                FolderSharesModel.shared_with_user_id == target_user_id,
            ).first()
            if not share:
                raise RecordNotFoundError(message="Folder is not shared with this user.", extra={}, ip=ip)

            db.delete(share)
            audit.record(db, AuditAction.SHARE_REVOKED, target=target_user_id,
                         details={"resource_type": "folder", "resource_id": str(folder_id)})
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_revoke_share_user",
            ip_address=ip, metadata={"target_user_id": str(target_user_id)},
        )
        return {
            "status": "revoked",
            "folder_id": folder_id_encoded,
            "target_user_id": target_user_id_raw,
        }

    def list_folder_user_shares(
        self, bearer: Bearer, folder_id_encoded: str, ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip)

            shares = db.query(FolderSharesModel).filter(
                FolderSharesModel.folder_id == folder_id,
            ).all()

            users_list = [{
                "user_id": self.user_id_codec.encode(s.shared_with_user_id),
                "can_view": s.can_view, "can_download": s.can_download,
                "can_upload": s.can_upload, "can_edit": s.can_edit,
                "can_delete": s.can_delete, "can_share": s.can_share,
                "shared_at": s.shared_at.isoformat(),
                "expiration_date": s.expiration_date.isoformat() if s.expiration_date else None,
            } for s in shares]

            return {"folder_id": folder_id_encoded, "users": users_list}

    # ------------------------------------------------------------------
    # Sharing - per group
    # ------------------------------------------------------------------

    def share_folder_with_group(
        self, bearer: Bearer, folder_id_encoded: str, group_id_raw: str, ip: str,
        can_view: bool = True, can_download: bool = True, can_upload: bool = False,
        can_edit: bool = False, can_delete: bool = False, can_share: bool = False,
        expiration_date: str | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        try:
            group_id = self.group_id_codec.decode(group_id_raw)
        except Exception:
            raise ValidationError(message="Invalid group_id format.", extra={}, ip=ip)

        expires_at = self._parse_expiration(expiration_date, ip)
        requested_flags = {
            Capability.VIEW.value: can_view,
            Capability.DOWNLOAD.value: can_download,
            Capability.UPLOAD.value: can_upload,
            Capability.EDIT.value: can_edit,
            Capability.DELETE.value: can_delete,
            Capability.SHARE.value: can_share,
        }

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip, requested_flags)

            group = db.query(Groups).filter(Groups.id == group_id).first()
            if not group:
                raise RecordNotFoundError(message="Group not found.", extra={}, ip=ip)
            if not access_control.is_group_member(db, group_id, user_id):
                raise PermissionDeniedError(message="You are not a member of this group.", extra={}, ip=ip)

            existing = db.query(FolderGroupSharesModel).filter(
                FolderGroupSharesModel.folder_id == folder_id,
                FolderGroupSharesModel.group_id == group_id,
            ).first()
            if existing:
                raise ValidationError(message="Folder is already shared with this group.", extra={}, ip=ip)

            group_name = group.name
            member_count = db.query(GroupMembers).filter(
                GroupMembers.group_id == group_id,
            ).count()

            share = FolderGroupSharesModel(
                folder_id=folder_id,
                group_id=group_id,
                shared_by_user_id=user_id,
                can_view=can_view, can_download=can_download, can_upload=can_upload,
                can_edit=can_edit, can_delete=can_delete, can_share=can_share,
                expiration_date=expires_at,
            )
            db.add(share)
            audit.record(db, AuditAction.SHARE_GRANTED, target_type="folder", target_id=folder_id,
                         group_id=group_id)
            db.commit()
            db.refresh(share)

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_share_group",
            ip_address=ip, metadata={"group_id": str(group_id), "group_name": group_name},
        )
        return {
            "folder_id": folder_id_encoded, "group_id": self.group_id_codec.encode(group_id), "group_name": group_name,
            "can_view": share.can_view, "can_download": share.can_download,
            "can_upload": share.can_upload, "can_edit": share.can_edit,
            "can_delete": share.can_delete, "can_share": share.can_share,
            "shared_with_count": member_count,
            "shared_at": share.shared_at.isoformat(),
            "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
        }

    def revoke_folder_group_share(
        self, bearer: Bearer, folder_id_encoded: str, group_id_raw: str, ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        try:
            group_id = self.group_id_codec.decode(group_id_raw)
        except Exception:
            raise ValidationError(message="Invalid group_id format.", extra={}, ip=ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip)

            share = db.query(FolderGroupSharesModel).filter(
                FolderGroupSharesModel.folder_id == folder_id,
                FolderGroupSharesModel.group_id == group_id,
            ).first()
            if not share:
                raise RecordNotFoundError(message="Folder is not shared with this group.", extra={}, ip=ip)

            group = db.query(Groups).filter(Groups.id == group_id).first()
            group_name = group.name if group else ""

            db.delete(share)
            audit.record(db, AuditAction.SHARE_REVOKED, target_type="folder", target_id=folder_id,
                         group_id=group_id)
            db.commit()

        self.audit.log_action(
            folder_id=folder_id, user_id=user_id, action="folder_revoke_share_group",
            ip_address=ip,
            metadata={"group_id": str(group_id), "group_name": group_name},
        )
        return {"status": "revoked", "folder_id": folder_id_encoded, "group_id": self.group_id_codec.encode(group_id)}

    def list_folder_group_shares(
        self, bearer: Bearer, folder_id_encoded: str, ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        folder_id = self._decode_folder_id(folder_id_encoded, ip)

        with SessionLocal() as db:
            folder = self._get_folder_or_404(db, folder_id, ip)
            self._assert_can_manage_folder_share(db, folder, user_id, ip)

            shares = (
                db.query(FolderGroupSharesModel, Groups.name)
                .join(Groups, Groups.id == FolderGroupSharesModel.group_id)
                .filter(FolderGroupSharesModel.folder_id == folder_id)
                .all()
            )

            groups_list = [{
                "group_id": self.group_id_codec.encode(s.group_id), "group_name": name,
                "can_view": s.can_view, "can_download": s.can_download,
                "can_upload": s.can_upload, "can_edit": s.can_edit,
                "can_delete": s.can_delete, "can_share": s.can_share,
                "shared_at": s.shared_at.isoformat(),
                "expiration_date": s.expiration_date.isoformat() if s.expiration_date else None,
            } for s, name in shares]

            return {"folder_id": folder_id_encoded, "groups": groups_list}
