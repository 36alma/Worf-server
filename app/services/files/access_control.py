"""
Megosztott jogkör-számítási és öröklési motor a fájlokhoz és mappákhoz.

Nem a globális RBAC (`@RequiredPermissions`/`@RequiredGroupPermissions`) mintát
követi - az szerep->jogosultság alapú ("ez a szerep bármit megtehet bárhol").
Itt objektum-szintű ACL-ről van szó: "ez a felhasználó/csoport mit tehet EZEN
a konkrét fájlon/mappán", ugyanabban a stílusban, ahogy a FileGroupSharesModel
már működik, kiegészítve a mappák örökléses hozzáférésével.

A jogkör-számítás additív: egy elem saját tulajdonosi/scope/megosztás állapota
ÉS minden őse (mappáknál a szülőlánc) hozzájárul az effektív jogkörhöz. Nincs
tiltó/felülíró szabály - ha bárhol a láncban megvan egy jogkör, az érvényes.
"""
import datetime
import uuid
from enum import Enum
from typing import Any

from sqlalchemy.orm import Session

from core.errorhandel import PermissionDeniedError
from models.files.files import Files
from models.files.folders import Folders
from models.files.files_shares import FileSharesModel
from models.files.file_group_shares import FileGroupSharesModel
from models.files.folder_shares import FolderSharesModel
from models.files.folder_group_shares import FolderGroupSharesModel
from models.group.group_members_models import GroupMembers

MAX_FOLDER_DEPTH = 20


class Capability(str, Enum):
    VIEW = "can_view"
    DOWNLOAD = "can_download"
    UPLOAD = "can_upload"
    EDIT = "can_edit"
    DELETE = "can_delete"
    SHARE = "can_share"


ALL_CAPABILITIES: frozenset[Capability] = frozenset(Capability)


def _is_full(caps: set[Capability]) -> bool:
    return len(caps) == len(ALL_CAPABILITIES)


def _not_expired(expiration_date: datetime.datetime | None) -> bool:
    return expiration_date is None or expiration_date > datetime.datetime.now()


def _flags_to_capabilities(share_row: Any) -> set[Capability]:
    return {c for c in Capability if getattr(share_row, c.value, False)}


def is_group_member(db: Session, group_id: uuid.UUID | None, user_id: uuid.UUID) -> bool:
    """Visszaadja, hogy a felhasználó tagja-e a megadott csoportnak."""
    if not group_id:
        return False
    return db.query(GroupMembers).filter(
        GroupMembers.group_id == group_id,
        GroupMembers.user_id == user_id,
    ).first() is not None


def get_folder_ancestors(db: Session, folder: Folders) -> list[Folders]:
    """Felfelé sétál a `parent_folder_id` láncon a mappa szülőjétől a gyökérig.

    `MAX_FOLDER_DEPTH`-es véghatárral és ciklusvédelemmel - ezeket létrehozáskor/
    áthelyezéskor is kikényszerítjük, itt csak defenzív biztosíték.
    """
    ancestors: list[Folders] = []
    seen: set[uuid.UUID] = {folder.id}
    current = folder
    while current.parent_folder_id is not None and len(ancestors) < MAX_FOLDER_DEPTH:
        if current.parent_folder_id in seen:
            break
        parent = db.query(Folders).filter(Folders.id == current.parent_folder_id).first()
        if parent is None:
            break
        ancestors.append(parent)
        seen.add(parent.id)
        current = parent
    return ancestors


def _direct_folder_capabilities(
    db: Session, folder: Folders, user_id: uuid.UUID,
) -> set[Capability]:
    """A mappa SAJÁT szintjén (öröklés nélkül) érvényes jogkörök."""
    if folder.owner_id == user_id:
        return set(ALL_CAPABILITIES)

    caps: set[Capability] = set()

    if folder.scope == "group" and is_group_member(db, folder.group_id, user_id):
        caps |= {Capability.VIEW, Capability.DOWNLOAD}

    user_share = db.query(FolderSharesModel).filter(
        FolderSharesModel.folder_id == folder.id,
        FolderSharesModel.shared_with_user_id == user_id,
    ).first()
    if user_share and _not_expired(user_share.expiration_date):
        caps |= _flags_to_capabilities(user_share)

    group_shares = (
        db.query(FolderGroupSharesModel)
        .join(GroupMembers, GroupMembers.group_id == FolderGroupSharesModel.group_id)
        .filter(
            FolderGroupSharesModel.folder_id == folder.id,
            GroupMembers.user_id == user_id,
        )
        .all()
    )
    for share in group_shares:
        if _not_expired(share.expiration_date):
            caps |= _flags_to_capabilities(share)

    return caps


def folder_effective_capabilities(
    db: Session, folder: Folders, user_id: uuid.UUID,
) -> set[Capability]:
    """A mappára vonatkozó effektív (a saját szint + minden ős uniója) jogkörök."""
    caps = _direct_folder_capabilities(db, folder, user_id)
    if _is_full(caps):
        return caps
    for ancestor in get_folder_ancestors(db, folder):
        caps |= _direct_folder_capabilities(db, ancestor, user_id)
        if _is_full(caps):
            break
    return caps


def has_folder_capability(
    db: Session, folder: Folders, user_id: uuid.UUID, capability: Capability,
) -> bool:
    return capability in folder_effective_capabilities(db, folder, user_id)


def file_effective_capabilities(db: Session, file: Files, user_id: uuid.UUID) -> set[Capability]:
    """A fájlra vonatkozó effektív jogkörök: a fájl saját adatai (tulajdonos/scope/
    közvetlen megosztás) ÉS - ha a fájl egy mappában van - a mappára (és annak
    őseire) számított effektív jogkörök uniója (öröklés)."""
    if file.owner_id == user_id:
        return set(ALL_CAPABILITIES)

    caps: set[Capability] = set()

    if file.scope == "group" and is_group_member(db, file.group_id, user_id):
        caps |= {Capability.VIEW, Capability.DOWNLOAD}

    user_share = db.query(FileSharesModel).filter(
        FileSharesModel.file_id == file.id,
        FileSharesModel.shared_with_user_id == user_id,
    ).first()
    if user_share and _not_expired(user_share.expiration_date):
        caps |= _flags_to_capabilities(user_share)

    group_shares = (
        db.query(FileGroupSharesModel)
        .join(GroupMembers, GroupMembers.group_id == FileGroupSharesModel.group_id)
        .filter(
            FileGroupSharesModel.file_id == file.id,
            GroupMembers.user_id == user_id,
        )
        .all()
    )
    for share in group_shares:
        if _not_expired(share.expiration_date):
            caps |= _flags_to_capabilities(share)

    if not _is_full(caps) and file.folder_id is not None:
        folder = db.query(Folders).filter(Folders.id == file.folder_id).first()
        if folder is not None:
            caps |= folder_effective_capabilities(db, folder, user_id)

    return caps


def has_file_capability(
    db: Session, file: Files, user_id: uuid.UUID, capability: Capability,
) -> bool:
    return capability in file_effective_capabilities(db, file, user_id)


def assert_has_capability(
    effective: set[Capability], capability: Capability, ip: str,
    message: str = "Access denied.",
) -> None:
    if capability not in effective:
        raise PermissionDeniedError(message=message, extra={}, ip=ip)


def assert_can_delegate(
    effective: set[Capability],
    requested_flags: dict[str, bool],
    ip: str,
) -> None:
    """Ellenőrzi, hogy a delegáló megoszthatja-e a kért jogköröket: rendelkeznie
    kell `can_share`-rel, és csak olyan flag-et adhat tovább, ami a saját effektív
    jogkör-halmazának is része (jogosultság-eszkaláció megakadályozása)."""
    if Capability.SHARE not in effective:
        raise PermissionDeniedError(
            message="You do not have permission to share this resource.", extra={}, ip=ip)
    for cap in Capability:
        if requested_flags.get(cap.value, False) and cap not in effective:
            raise PermissionDeniedError(
                message=(
                    f"Cannot grant '{cap.value}' - you do not have this "
                    "capability yourself."
                ),
                extra={},
                ip=ip,
            )
