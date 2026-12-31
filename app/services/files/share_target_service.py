"""
Megosztási célpontok: kikkel és milyen jogkörökkel oszthatok meg egy fájlt vagy mappát.

Egy célcsoportra (illetve a csoport tagjaira) a megosztható jogkör-halmaz:

    a hívó effektív jogköre az elemen (mappánál az ősöktől örökölt is)  ∩  a hívó csoportbeli (szerepkör-alapú) fájljogai

A csoportbeli fájljogok leképezése (a palette katalógussal egyezően):
    group.file.read   -> can_view, can_download
    group.file.upload -> can_edit, can_delete (mappánál can_upload is)
    group.file.share  -> can_share

Ha a metszet üres, a csoport (és a tagjai emiatt) nem jelenik meg a listában.
Felhasználók esetén ugyanez érvényes a közös csoporton belül; ha több közös
csoport van, a jogkörök uniója számít.
"""
import uuid
from typing import Any

from db.session import SessionLocal
from models.files.files import Files
from models.files.files_shares import FileSharesModel
from models.files.file_group_shares import FileGroupSharesModel
from models.files.folder_group_shares import FolderGroupSharesModel
from models.files.folder_shares import FolderSharesModel
from models.group.group_members_models import GroupMembers
from models.group.group_permissions_model import GroupPermissions
from models.group.group_role_permission_model import GroupRolePermission
from models.group.groups_model import Groups
from models.user.user_model import User
from core.errorhandel import RecordNotFoundError, ValidationError
from schemas.IN.bearer import Bearer
from services.files import access_control
from services.files.access_control import Capability
from services.files.folder_service import FolderService
from services.files.share_service import FileShareService
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID

GROUP_FILE_PERMISSION_CAPABILITIES: dict[str, frozenset[Capability]] = {
    "group.file.read": frozenset({Capability.VIEW, Capability.DOWNLOAD}),
    "group.file.upload": frozenset({Capability.UPLOAD, Capability.EDIT, Capability.DELETE}),
    "group.file.share": frozenset({Capability.SHARE}),
}

_FILE_FLAGS: tuple[Capability, ...] = (
    Capability.VIEW, Capability.DOWNLOAD, Capability.EDIT, Capability.DELETE, Capability.SHARE,
)
# Fájlon a feltöltés nem értelmezhető, ezért a `can_upload` csak mappánál szerepel.
_FOLDER_FLAGS: tuple[Capability, ...] = (*_FILE_FLAGS, Capability.UPLOAD)

Grantable = dict[uuid.UUID, tuple[str, set[Capability]]]


def _caps_to_flags(caps: set[Capability], flags: tuple[Capability, ...]) -> dict[str, bool]:
    return {c.value: c in caps for c in flags}


class FileShareTargetService:

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()
        self.share_service = FileShareService()

    def _load_file_context(
        self, db: Any, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None,
    ) -> tuple[uuid.UUID, uuid.UUID, Grantable]:
        """(user_id, file_id, {group_id: (név, megosztható jogkörök)})."""
        user_id = self.share_service._resolve_user(bearer, ip, user_id)  # pyright: ignore[reportPrivateUsage]

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        db_file = db.query(Files).filter(Files.id == file_id).first()
        if not db_file:
            raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

        # Csak a tulajdonos vagy `can_share` jogú felhasználó oszthat meg.
        FileShareService._assert_can_manage_share(db, db_file, user_id, ip)  # pyright: ignore[reportPrivateUsage]
        item_caps = access_control.file_effective_capabilities(db, db_file, user_id) & set(_FILE_FLAGS)

        own_group_id = db_file.group_id if db_file.scope == "group" else None
        return user_id, file_id, self._grantable_groups(db, user_id, item_caps, own_group_id)

    def _load_folder_context(
        self, db: Any, bearer: Bearer | None, folder_id_encoded: str, ip: str,
        user_id: uuid.UUID | None,
    ) -> tuple[uuid.UUID, uuid.UUID, Grantable]:
        """(user_id, folder_id, {group_id: (név, megosztható jogkörök)})."""
        user_id = self.share_service._resolve_user(bearer, ip, user_id)  # pyright: ignore[reportPrivateUsage]

        try:
            folder_id = self.folder_id_codec.decode(folder_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        folder = FolderService._get_folder_or_404(db, folder_id, ip)  # pyright: ignore[reportPrivateUsage]
        FolderService._assert_can_manage_folder_share(db, folder, user_id, ip)  # pyright: ignore[reportPrivateUsage]
        item_caps = access_control.folder_effective_capabilities(db, folder, user_id)

        own_group_id = folder.group_id if folder.scope == "group" else None
        return user_id, folder_id, self._grantable_groups(db, user_id, item_caps, own_group_id)

    @staticmethod
    def _grantable_groups(
        db: Any, user_id: uuid.UUID, item_caps: set[Capability], own_group_id: uuid.UUID | None,
    ) -> Grantable:
        rows = (
            db.query(GroupMembers.group_id, Groups.name, GroupPermissions.name)
            .join(Groups, Groups.id == GroupMembers.group_id)
            .outerjoin(GroupRolePermission, GroupRolePermission.group_role_id == GroupMembers.group_role_id)
            .outerjoin(GroupPermissions, GroupPermissions.id == GroupRolePermission.group_permission_id)
            .filter(GroupMembers.user_id == user_id)
            .all()
        )
        group_names: dict[uuid.UUID, str] = {}
        group_caps: dict[uuid.UUID, set[Capability]] = {}
        for group_id, group_name, permission_name in rows:
            group_names[group_id] = group_name
            caps = group_caps.setdefault(group_id, set())
            caps |= GROUP_FILE_PERMISSION_CAPABILITIES.get(permission_name, frozenset())

        # Csoport-scope elemnél a saját csoportja nem célpont (már eleve hozzáfér).
        return {
            gid: (group_names[gid], caps & item_caps)
            for gid, caps in group_caps.items()
            if caps & item_caps and gid != own_group_id
        }

    def _group_entries(
        self, grantable: Grantable, shared_group_ids: set[uuid.UUID], flags: tuple[Capability, ...],
    ) -> list[dict[str, Any]]:
        groups: list[dict[str, Any]] = [
            {
                "group_id": self.group_id_codec.encode(gid),
                "group_name": name,
                "already_shared": gid in shared_group_ids,
                **_caps_to_flags(caps, flags),
            }
            for gid, (name, caps) in grantable.items()
        ]
        groups.sort(key=lambda g: str(g["group_name"]).lower())
        return groups

    def _user_entries(
        self, db: Any, me: uuid.UUID, grantable: Grantable, shared_user_ids: set[uuid.UUID],
        flags: tuple[Capability, ...],
    ) -> list[dict[str, Any]]:
        members = (
            db.query(GroupMembers.group_id, User)
            .join(User, User.id == GroupMembers.user_id)
            .filter(
                GroupMembers.group_id.in_(list(grantable.keys())),
                GroupMembers.user_id != me,
                User.is_active.is_(True),
            )
            .all()
        )

        by_user: dict[uuid.UUID, dict[str, Any]] = {}
        for group_id, user in members:
            entry = by_user.setdefault(user.id, {
                "user_id": self.user_id_codec.encode(user.id),
                "username": user.username,
                "full_name": user.full_name,
                "already_shared": user.id in shared_user_ids,
                "groups": [],
                "_caps": set(),
            })
            group_name, caps = grantable[group_id]
            entry["groups"].append({
                "group_id": self.group_id_codec.encode(group_id),
                "group_name": group_name,
                **_caps_to_flags(caps, flags),
            })
            entry["_caps"] |= caps

        users: list[dict[str, Any]] = []
        for entry in by_user.values():
            caps = entry.pop("_caps")
            users.append({**entry, **_caps_to_flags(caps, flags)})
        users.sort(key=lambda u: str(u["username"]).lower())
        return users

    def list_group_targets(
        self, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            _, file_id, grantable = self._load_file_context(db, bearer, file_id_encoded, ip, user_id)
            shared_group_ids: set[uuid.UUID] = {
                row[0] for row in db.query(FileGroupSharesModel.group_id)
                .filter(FileGroupSharesModel.file_id == file_id).all()
            }
            groups = self._group_entries(grantable, shared_group_ids, _FILE_FLAGS)
            return {"file_id": file_id_encoded, "groups": groups}

    def list_user_targets(
        self, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            me, file_id, grantable = self._load_file_context(db, bearer, file_id_encoded, ip, user_id)
            shared_user_ids: set[uuid.UUID] = {
                row[0] for row in db.query(FileSharesModel.shared_with_user_id)
                .filter(FileSharesModel.file_id == file_id).all()
            }
            users = self._user_entries(db, me, grantable, shared_user_ids, _FILE_FLAGS)
            return {"file_id": file_id_encoded, "users": users}

    def list_folder_group_targets(
        self, bearer: Bearer | None, folder_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            _, folder_id, grantable = self._load_folder_context(db, bearer, folder_id_encoded, ip, user_id)
            shared_group_ids: set[uuid.UUID] = {
                row[0] for row in db.query(FolderGroupSharesModel.group_id)
                .filter(FolderGroupSharesModel.folder_id == folder_id).all()
            }
            groups = self._group_entries(grantable, shared_group_ids, _FOLDER_FLAGS)
            return {"folder_id": folder_id_encoded, "groups": groups}

    def list_folder_user_targets(
        self, bearer: Bearer | None, folder_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            me, folder_id, grantable = self._load_folder_context(db, bearer, folder_id_encoded, ip, user_id)
            shared_user_ids: set[uuid.UUID] = {
                row[0] for row in db.query(FolderSharesModel.shared_with_user_id)
                .filter(FolderSharesModel.folder_id == folder_id).all()
            }
            users = self._user_entries(db, me, grantable, shared_user_ids, _FOLDER_FLAGS)
            return {"folder_id": folder_id_encoded, "users": users}
