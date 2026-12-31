"""
"Velem megosztott fájlok" részletes, szűrhető nézete (csak fájlok).

A `SharedViewService` (`/shared-with-me/list`) lapos listát ad; ez a nézet
fájlonként megmondja, MIÉRT és KITŐL látom a fájlt (`sources[]`), és szűrhető:
forrás-típus, csoport, megosztó felhasználó, időszak, név, MIME-típus.

Források (egy fájlnak több is lehet):
    user         - közvetlen megosztás nekem (`files_shares`)
    group        - egy csoportomnak megosztva (`files_group_shares`)
    group_scope  - a fájl egy csoportom saját (`scope="group"`) fájlja

A saját, a törölt és a lejárt megosztású fájlok kimaradnak. Mappából örökölt
hozzáférés nem szerepel (azt a mappa-nézet mutatja).
"""
import datetime
import uuid
from typing import Any

from sqlalchemy import or_

from db.session import SessionLocal
from models.files.files import Files
from models.files.files_shares import FileSharesModel
from models.files.file_group_shares import FileGroupSharesModel
from models.group.group_members_models import GroupMembers
from models.group.groups_model import Groups
from models.user.user_model import User
from core.errorhandel import AuthenticationError, ValidationError
from schemas.IN.bearer import Bearer
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID
from services.files import access_control

_FLAGS = ("can_view", "can_download", "can_edit", "can_delete", "can_share")


class SharedFilesService:

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    @staticmethod
    def _naive(value: datetime.datetime | None) -> datetime.datetime | None:
        return value.replace(tzinfo=None) if value is not None else None

    def _decode(self, codec: Any, raw: str | None, label: str, ip: str) -> uuid.UUID | None:
        if not raw:
            return None
        try:
            return codec.decode(raw)
        except Exception:
            raise ValidationError(message=f"Invalid {label} format.", extra={}, ip=ip)

    @staticmethod
    def _collect_sources(db: Any, user_id: uuid.UUID, now: datetime.datetime) -> list[dict[str, Any]]:
        """Az összes (nem lejárt) forrás-rekord szűrés nélkül."""
        my_groups = {
            gid for (gid,) in db.query(GroupMembers.group_id)
            .filter(GroupMembers.user_id == user_id).all()
        }
        raw: list[dict[str, Any]] = []
        for share in db.query(FileSharesModel).filter(
            FileSharesModel.shared_with_user_id == user_id,
            or_(FileSharesModel.expiration_date.is_(None), FileSharesModel.expiration_date > now),
        ).all():
            raw.append({
                "file_id": share.file_id, "type": "user", "group_id": None,
                "shared_by": share.shared_by_user_id, "shared_at": share.shared_at,
                "expiration_date": share.expiration_date, "row": share,
            })
        if not my_groups:
            return raw
        for gshare in db.query(FileGroupSharesModel).filter(
            FileGroupSharesModel.group_id.in_(my_groups),
            or_(FileGroupSharesModel.expiration_date.is_(None),
                FileGroupSharesModel.expiration_date > now),
        ).all():
            raw.append({
                "file_id": gshare.file_id, "type": "group", "group_id": gshare.group_id,
                "shared_by": gshare.shared_by_user_id, "shared_at": gshare.shared_at,
                "expiration_date": gshare.expiration_date, "row": gshare,
            })
        for sf in db.query(Files).filter(
            Files.scope == "group", Files.group_id.in_(my_groups),
            Files.deleted_at.is_(None), Files.owner_id != user_id,
        ).all():
            raw.append({
                "file_id": sf.id, "type": "group_scope", "group_id": sf.group_id,
                "shared_by": sf.owner_id, "shared_at": sf.uploaded_at,
                "expiration_date": None, "row": None,
            })
        return raw

    @staticmethod
    def _facet(
        raw: list[dict[str, Any]], key: str, label_fn: Any, enc_fn: Any, id_key: str, name_key: str,
    ) -> list[dict[str, Any]]:
        buckets: dict[Any, set[uuid.UUID]] = {}
        for r in raw:
            if r[key] is not None:
                buckets.setdefault(r[key], set()).add(r["file_id"])
        out = [
            {id_key: enc_fn(k), name_key: label_fn(k), "file_count": len(ids)}
            for k, ids in buckets.items()
        ]
        out.sort(key=lambda e: str(e[name_key]).lower())
        return out

    def _build_facets(
        self, raw: list[dict[str, Any]], group_names: dict[uuid.UUID, str], sharer_name: Any,
    ) -> dict[str, Any]:
        def group_label(gid: uuid.UUID) -> str:
            return group_names.get(gid, "")

        return {
            "groups": self._facet(
                raw, "group_id", group_label,
                self.group_id_codec.encode, "group_id", "group_name"),
            "shared_by": self._facet(
                raw, "shared_by", sharer_name, self.user_id_codec.encode, "user_id", "username"),
            "sources": [
                {"source": t, "file_count": len({r["file_id"] for r in raw if r["type"] == t})}
                for t in ("user", "group", "group_scope")
                if any(r["type"] == t for r in raw)
            ],
        }

    @staticmethod
    def _source_matches(
        r: dict[str, Any], source: str | None, f_group: uuid.UUID | None,
        f_sharer: uuid.UUID | None, shared_from: datetime.datetime | None,
        shared_to: datetime.datetime | None,
    ) -> bool:
        shared_at = r["shared_at"]
        checks = (
            not source or r["type"] == source,
            not f_group or r["group_id"] == f_group,
            not f_sharer or r["shared_by"] == f_sharer,
            not shared_from or (shared_at is not None and shared_at >= shared_from),
            not shared_to or (shared_at is not None and shared_at <= shared_to),
        )
        return all(checks)

    @staticmethod
    def _file_matches(f: Files, q: str | None, mime_type: str | None) -> bool:
        if q and q.strip().lower() not in f.original_name.lower():
            return False
        if mime_type and not f.mime_type.lower().startswith(mime_type.strip().lower()):
            return False
        return True

    def list_shared_files(
        self,
        bearer: Bearer,
        ip: str,
        offset: int = 0,
        limit: int = 20,
        source: str | None = None,
        group_id_raw: str | None = None,
        shared_by_raw: str | None = None,
        shared_from: datetime.datetime | None = None,
        shared_to: datetime.datetime | None = None,
        q: str | None = None,
        mime_type: str | None = None,
        sort: str = "shared_at",
        order: str = "desc",
        include_own: bool = True,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        f_group = self._decode(self.group_id_codec, group_id_raw, "group_id", ip)
        f_sharer = self._decode(self.user_id_codec, shared_by_raw, "shared_by_user_id", ip)
        shared_from = self._naive(shared_from)
        shared_to = self._naive(shared_to)

        with SessionLocal() as db:
            raw = self._collect_sources(db, user_id, datetime.datetime.now())
            file_ids = {r["file_id"] for r in raw}
            files = {
                f.id: f for f in db.query(Files).filter(
                    Files.id.in_(file_ids), Files.deleted_at.is_(None),
                ).all()
            } if file_ids else {}
            # Saját fájl csak akkor szerepel, ha csoportnak osztottam meg (és kérték).
            raw = [
                r for r in raw
                if r["file_id"] in files and (
                    files[r["file_id"]].owner_id != user_id
                    or (include_own and r["type"] == "group")
                )
            ]

            group_ids = {r["group_id"] for r in raw if r["group_id"]}
            group_names = {
                g.id: g.name for g in db.query(Groups).filter(Groups.id.in_(group_ids)).all()
            } if group_ids else {}
            user_ids = {r["shared_by"] for r in raw} | {f.owner_id for f in files.values()}
            usernames = {
                u.id: u.username for u in db.query(User).filter(User.id.in_(user_ids)).all()
            } if user_ids else {}

            def name_of(uid: uuid.UUID) -> str:
                return usernames.get(uid, "")

            facets = self._build_facets(raw, group_names, name_of)

            matched: dict[uuid.UUID, list[dict[str, Any]]] = {}
            for r in raw:
                if (self._source_matches(r, source, f_group, f_sharer, shared_from, shared_to)
                        and self._file_matches(files[r["file_id"]], q, mime_type)):
                    matched.setdefault(r["file_id"], []).append(r)

            def latest(fid: uuid.UUID) -> datetime.datetime:
                return max((s["shared_at"] for s in matched[fid] if s["shared_at"]),
                           default=datetime.datetime.min)

            def by_name(fid: uuid.UUID) -> str:
                return files[fid].original_name.lower()

            def by_size(fid: uuid.UUID) -> int:
                return files[fid].size_bytes or 0

            sort_keys: dict[str, Any] = {"shared_at": latest, "name": by_name, "size": by_size}
            ordered = sorted(matched, key=sort_keys.get(sort, latest), reverse=(order == "desc"))

            page = ordered[offset:offset + limit]
            shareable = access_control.shareable_file_ids(db, [files[fid] for fid in page], user_id)
            items = [
                {
                    **self._file_item(files[fid], matched[fid], latest(fid), group_names, name_of, user_id),
                    "can_share": fid in shareable,
                }
                for fid in page
            ]
            return {
                "files": items, "total": len(ordered),
                "offset": offset, "limit": limit, "facets": facets,
            }

    def _file_item(
        self, f: Files, sources: list[dict[str, Any]], latest_at: datetime.datetime,
        group_names: dict[uuid.UUID, str], name_of: Any, user_id: uuid.UUID,
    ) -> dict[str, Any]:
        srcs = sorted(sources, key=lambda s: s["shared_at"] or datetime.datetime.min, reverse=True)
        return {
            "id": self.file_id_codec.encode(f.id),
            "original_name": f.original_name,
            "mime_type": f.mime_type,
            "size_bytes": f.size_bytes,
            "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else "",
            "folder_id": self.folder_id_codec.encode(f.folder_id) if f.folder_id else None,
            "is_owner": f.owner_id == user_id,
            "owner": {"user_id": self.user_id_codec.encode(f.owner_id), "username": name_of(f.owner_id)},
            "latest_shared_at": latest_at.isoformat(),
            "sources": [self._source_item(s, group_names, name_of) for s in srcs],
        }

    def _source_item(self, s: dict[str, Any], group_names: dict[uuid.UUID, str], sharer_name: Any) -> dict[str, Any]:
        row = s["row"]
        flags = (
            {k: bool(getattr(row, k, False)) for k in _FLAGS} if row is not None
            else {"can_view": True, "can_download": True, "can_edit": False,
                  "can_delete": False, "can_share": False}
        )
        gid = s["group_id"]
        return {
            "type": s["type"],
            "group_id": self.group_id_codec.encode(gid) if gid else None,
            "group_name": group_names.get(gid) if gid else None,
            "shared_by": {
                "user_id": self.user_id_codec.encode(s["shared_by"]),
                "username": sharer_name(s["shared_by"]),
            },
            "shared_at": s["shared_at"].isoformat() if s["shared_at"] else None,
            "expiration_date": s["expiration_date"].isoformat() if s["expiration_date"] else None,
            **flags,
        }
