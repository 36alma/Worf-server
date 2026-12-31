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
from collections.abc import Collection
from enum import Enum
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, literal, or_, select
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


def owns(db: Session, item: Files | Folders, user_id: uuid.UUID) -> bool:
    """Tulajdonosi jog. Csoportos elemnél csak az aktuális tagsággal együtt él: aki kilépett a csoportból, annak a
    saját feltöltése és mappája is a csoporté marad."""
    if item.owner_id != user_id:
        return False
    return item.scope != "group" or is_group_member(db, item.group_id, user_id)


def owned_condition(model: type[Files] | type[Folders], user_id: uuid.UUID) -> ColumnElement[bool]:
    """Az `owns` lekérdezésbe építhető párja."""
    return and_(model.owner_id == user_id, or_(model.scope != "group", model.group_id.in_(_my_groups(user_id))))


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
    if owns(db, folder, user_id):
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
    if owns(db, file, user_id):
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


def _active_share(share: Any, capability: Capability, now: datetime.datetime) -> ColumnElement[bool]:
    """Le nem járt megosztás, amely megadja a kért jogkört."""
    flag = getattr(share, capability.value)
    return and_(flag.is_(True), or_(share.expiration_date.is_(None), share.expiration_date > now))


def _my_groups(user_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    return select(GroupMembers.group_id).where(GroupMembers.user_id == user_id)


def _own_or_shared_folder(user_id: uuid.UUID, capability: Capability) -> list[ColumnElement[bool]]:
    """A mappa saját szintjén a jogot adó feltételek: tulajdon, illetve user- vagy csoportmegosztás."""
    now = datetime.datetime.now()
    return [
        owned_condition(Folders, user_id),
        Folders.id.in_(select(FolderSharesModel.folder_id).where(
            FolderSharesModel.shared_with_user_id == user_id,
            _active_share(FolderSharesModel, capability, now))),
        Folders.id.in_(select(FolderGroupSharesModel.folder_id).where(
            FolderGroupSharesModel.group_id.in_(_my_groups(user_id)),
            _active_share(FolderGroupSharesModel, capability, now))),
    ]


def _with_descendants(roots: list[ColumnElement[bool]], name: str) -> Select[tuple[uuid.UUID]]:
    """A feltételnek megfelelő mappák és - az öröklés miatt - minden leszármazottjuk."""
    direct = select(Folders.id.label("id"), literal(0).label("depth")).where(or_(*roots)).cte(name, recursive=True)
    tree = direct.union(
        select(Folders.id, direct.c.depth + 1)
        .join(direct, Folders.parent_folder_id == direct.c.id)
        .where(direct.c.depth < MAX_FOLDER_DEPTH))
    return select(tree.c.id)


def viewable_folder_ids(user_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    """Azok a mappák (subquery), amelyekre a felhasználónak VIEW joga van.

    A `folder_effective_capabilities` listázó lekérdezésbe építhető párja: ha az egyik szabály változik, a
    másikat is módosítani kell (az egyezésüket a `test_search_postgres.py` ellenőrzi)."""
    group_scope = and_(Folders.scope == "group", Folders.group_id.in_(_my_groups(user_id)))
    return _with_descendants(
        [*_own_or_shared_folder(user_id, Capability.VIEW), group_scope], "viewable_folders")


def shareable_folder_ids(user_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    """Azok a mappák (subquery), amelyeket a felhasználó megoszthat. A csoporttagság önmagában nem ad
    megosztási jogot, ezért a `viewable_folder_ids`-szel szemben a csoport-scope nem gyökérfeltétel."""
    return _with_descendants(_own_or_shared_folder(user_id, Capability.SHARE), "shareable_folders")


def viewable_file_condition(user_id: uuid.UUID) -> ColumnElement[bool]:
    """Szűrőfeltétel: a felhasználónak VIEW joga van a fájlra. A `file_effective_capabilities` listázó
    lekérdezésbe építhető párja (lásd a `viewable_folder_ids` megjegyzését). A kukát nem vizsgálja."""
    now, my_groups = datetime.datetime.now(), _my_groups(user_id)
    return or_(
        owned_condition(Files, user_id),
        and_(Files.scope == "group", Files.group_id.in_(my_groups)),
        Files.id.in_(select(FileSharesModel.file_id).where(
            FileSharesModel.shared_with_user_id == user_id,
            _active_share(FileSharesModel, Capability.VIEW, now))),
        Files.id.in_(select(FileGroupSharesModel.file_id).where(
            FileGroupSharesModel.group_id.in_(my_groups),
            _active_share(FileGroupSharesModel, Capability.VIEW, now))),
        Files.folder_id.in_(viewable_folder_ids(user_id)),
    )


def shareable_file_ids(db: Session, files: Collection[Files], user_id: uuid.UUID) -> set[uuid.UUID]:
    """A megadott fájlok közül azok, amelyeket a felhasználó megoszthat (egy lekérdezéssel)."""
    if not files:
        return set()
    now = datetime.datetime.now()
    condition = or_(
        owned_condition(Files, user_id),
        Files.id.in_(select(FileSharesModel.file_id).where(
            FileSharesModel.shared_with_user_id == user_id,
            _active_share(FileSharesModel, Capability.SHARE, now))),
        Files.id.in_(select(FileGroupSharesModel.file_id).where(
            FileGroupSharesModel.group_id.in_(_my_groups(user_id)),
            _active_share(FileGroupSharesModel, Capability.SHARE, now))),
        Files.folder_id.in_(shareable_folder_ids(user_id)),
    )
    return set(db.scalars(select(Files.id).where(Files.id.in_([f.id for f in files]), condition)))


def shareable_among_folders(db: Session, folders: Collection[Folders], user_id: uuid.UUID) -> set[uuid.UUID]:
    """A megadott mappák közül azok, amelyeket a felhasználó megoszthat (egy lekérdezéssel)."""
    if not folders:
        return set()
    return set(db.scalars(select(Folders.id).where(
        Folders.id.in_([f.id for f in folders]), Folders.id.in_(shareable_folder_ids(user_id)))))


def files_of_groups(group_ids: Collection[uuid.UUID]) -> ColumnElement[bool]:
    """Szűrőfeltétel: a csoportok saját és a közvetlenül velük megosztott fájljai (mint a csoport fájllistájában).
    Jogosultságot NEM ad: mindig a `viewable_file_condition` mellé kell, és csak a hívó saját csoportjaira."""
    return or_(
        and_(Files.scope == "group", Files.group_id.in_(group_ids)),
        Files.id.in_(select(FileGroupSharesModel.file_id).where(
            FileGroupSharesModel.group_id.in_(group_ids),
            _active_share(FileGroupSharesModel, Capability.VIEW, datetime.datetime.now()))),
    )


def has_file_capability(
    db: Session, file: Files, user_id: uuid.UUID, capability: Capability,
) -> bool:
    return capability in file_effective_capabilities(db, file, user_id)


def can_own_public_link(db: Session, file: Files, user_id: uuid.UUID) -> bool:
    """Élhet-e a fájlon a felhasználó nyilvános linkje: kell hozzá a megosztási jog, csoportos fájlnál pedig az aktuális
    tagság is - más úton (közvetlen vagy másik csoportnak szóló megosztás) kapott jog ott nem elég."""
    if file.scope == "group" and not is_group_member(db, file.group_id, user_id):
        return False
    return has_file_capability(db, file, user_id, Capability.SHARE)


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
