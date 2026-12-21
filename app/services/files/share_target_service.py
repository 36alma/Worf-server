"""
Megosztási célpontok: kikkel és milyen jogkörökkel oszthatok meg egy fájlt.

Egy célcsoportra (illetve a csoport tagjaira) a megosztható jogkör-halmaz:

    a hívó effektív jogköre a fájlon  ∩  a hívó csoportbeli (szerepkör-alapú) fájljogai

A csoportbeli fájljogok leképezése (a palette katalógussal egyezően):
    group.file.read   -> can_view, can_download
    group.file.upload -> can_edit, can_delete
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
from models.group.group_members_models import GroupMembers
from models.group.group_permissions_model import GroupPermissions
from models.group.group_role_permission_model import GroupRolePermission
from models.group.groups_model import Groups
from models.user.user_model import User
from core.errorhandel import RecordNotFoundError, ValidationError
from schemas.IN.bearer import Bearer
from services.files import access_control
from services.files.access_control import Capability
from services.files.share_service import FileShareService
from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID

GROUP_FILE_PERMISSION_CAPABILITIES: dict[str, frozenset[Capability]] = {
    "group.file.read": frozenset({Capability.VIEW, Capability.DOWNLOAD}),
    "group.file.upload": frozenset({Capability.EDIT, Capability.DELETE}),
    "group.file.share": frozenset({Capability.SHARE}),
}

_FLAG_ORDER: tuple[Capability, ...] = (
    Capability.VIEW, Capability.DOWNLOAD, Capability.EDIT, Capability.DELETE, Capability.SHARE,
)


def _caps_to_flags(caps: set[Capability]) -> dict[str, bool]:
    return {c.value: c in caps for c in _FLAG_ORDER}


class FileShareTargetService:

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()
        self.share_service = FileShareService()

    def _load_context(
        self, db: Any, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None,
    ) -> tuple[uuid.UUID, uuid.UUID, set[Capability], dict[uuid.UUID, tuple[str, set[Capability]]]]:
        """(user_id, file_id, a hívó fájl-jogai, {group_id: (név, megosztható jogkörök)})."""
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
        file_caps = access_control.file_effective_capabilities(db, db_file, user_id)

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

        # Csoport-scope fájlnál a saját csoportja nem célpont (már eleve hozzáfér).
        own_group_id = db_file.group_id if db_file.scope == "group" else None
        grantable = {
            gid: (group_names[gid], caps & file_caps)
            for gid, caps in group_caps.items()
            if caps & file_caps and gid != own_group_id
        }
        return user_id, file_id, file_caps, grantable

    def list_group_targets(
        self, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            _, file_id, _, grantable = self._load_context(db, bearer, file_id_encoded, ip, user_id)

            shared_group_ids = {
                row[0] for row in db.query(FileGroupSharesModel.group_id)
                .filter(FileGroupSharesModel.file_id == file_id).all()
            }

            groups = [
                {
                    "group_id": self.group_id_codec.encode(gid),
                    "group_name": name,
                    "already_shared": gid in shared_group_ids,
                    **_caps_to_flags(caps),
                }
                for gid, (name, caps) in grantable.items()
            ]
            groups.sort(key=lambda g: str(g["group_name"]).lower())
            return {"file_id": file_id_encoded, "groups": groups}

    def list_user_targets(
        self, bearer: Bearer | None, file_id_encoded: str, ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        with SessionLocal() as db:
            me, file_id, _, grantable = self._load_context(db, bearer, file_id_encoded, ip, user_id)
            if not grantable:
                return {"file_id": file_id_encoded, "users": []}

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

            shared_user_ids = {
                row[0] for row in db.query(FileSharesModel.shared_with_user_id)
                .filter(FileSharesModel.file_id == file_id).all()
            }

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
                    **_caps_to_flags(caps),
                })
                entry["_caps"] |= caps

            users: list[dict[str, Any]] = []
            for entry in by_user.values():
                caps = entry.pop("_caps")
                users.append({**entry, **_caps_to_flags(caps)})
            users.sort(key=lambda u: str(u["username"]).lower())
            return {"file_id": file_id_encoded, "users": users}
