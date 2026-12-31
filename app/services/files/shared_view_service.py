import datetime
import uuid
from typing import Any

from sqlalchemy import and_, or_

from db.session import SessionLocal
from models.files.files import Files
from models.files.folders import Folders
from models.files.files_shares import FileSharesModel
from models.files.file_group_shares import FileGroupSharesModel
from models.files.folder_shares import FolderSharesModel
from models.files.folder_group_shares import FolderGroupSharesModel
from models.group.group_members_models import GroupMembers
from core.errorhandel import AuthenticationError
from schemas.IN.bearer import Bearer
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files import access_control
from services.files.utils.get.files_id import FileID
from services.files.utils.get.folders_id import FolderID


class SharedViewService:
    """Az összes olyan fájl/mappa aggregált listája, ami a bejelentkezett
    felhasználóval van megosztva - közvetlen user-share-en, csoport-share-en,
    vagy a felhasználó bármely csoportjának `scope="group"` tartalmán
    keresztül, csoporthatáron átívelve. A saját tulajdonú elemeket kizárja."""

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.folder_id_codec = FolderID()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def list_shared_with_me(self, bearer: Bearer, offset: int, limit: int, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        now = datetime.datetime.now()
        not_expired = or_(FileSharesModel.expiration_date.is_(None),
                          FileSharesModel.expiration_date > now)
        group_not_expired = or_(FileGroupSharesModel.expiration_date.is_(None),
                                FileGroupSharesModel.expiration_date > now)
        folder_not_expired = or_(FolderSharesModel.expiration_date.is_(None),
                                 FolderSharesModel.expiration_date > now)
        folder_group_not_expired = or_(FolderGroupSharesModel.expiration_date.is_(None),
                                       FolderGroupSharesModel.expiration_date > now)

        with SessionLocal() as db:
            member_group_ids = [
                g[0] for g in db.query(GroupMembers.group_id)
                .filter(GroupMembers.user_id == user_id).all()
            ]

            file_conditions = [
                Files.id.in_(
                    db.query(FileSharesModel.file_id).filter(
                        FileSharesModel.shared_with_user_id == user_id, not_expired,
                    )
                ),
            ]
            folder_conditions = [
                Folders.id.in_(
                    db.query(FolderSharesModel.folder_id).filter(
                        FolderSharesModel.shared_with_user_id == user_id, folder_not_expired,
                    )
                ),
            ]
            if member_group_ids:
                file_conditions.append(
                    Files.id.in_(
                        db.query(FileGroupSharesModel.file_id).filter(
                            FileGroupSharesModel.group_id.in_(member_group_ids),
                            group_not_expired,
                        )
                    )
                )
                file_conditions.append(
                    and_(Files.scope == "group", Files.group_id.in_(member_group_ids))
                )
                folder_conditions.append(
                    Folders.id.in_(
                        db.query(FolderGroupSharesModel.folder_id).filter(
                            FolderGroupSharesModel.group_id.in_(member_group_ids),
                            folder_group_not_expired,
                        )
                    )
                )
                folder_conditions.append(
                    and_(Folders.scope == "group", Folders.group_id.in_(member_group_ids))
                )

            file_base = db.query(Files).filter(
                Files.deleted_at.is_(None),
                Files.owner_id != user_id,
                or_(*file_conditions),
            )
            folder_base = db.query(Folders).filter(
                Folders.deleted_at.is_(None),
                Folders.owner_id != user_id,
                or_(*folder_conditions),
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
                "is_owner": False,
                "folder_id": self.folder_id_codec.encode(f.folder_id) if f.folder_id else None,
                "can_share": f.id in shareable_files,
            } for f in files]

            folder_items = [{
                "id": self.folder_id_codec.encode(f.id),
                "name": f.name,
                "scope": f.scope,
                "created_at": f.created_at.isoformat(),
                "is_owner": False,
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
