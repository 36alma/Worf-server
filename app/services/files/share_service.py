import uuid
from typing import Any

from db.session import SessionLocal
from models.files.files import Files
from models.files.file_group_shares import FileGroupSharesModel
from models.group.group_members_models import GroupMembers
from models.group.groups_model import Groups
from core.errorhandel import AuthenticationError, PermissionDeniedError, RecordNotFoundError, ValidationError
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from schemas.IN.bearer import Bearer
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID


class FileShareService:

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.audit = FileAuditService()

    def _resolve_user(self, bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def share_with_group(
        self,
        bearer: Bearer,
        file_id_encoded: str,
        group_id_raw: str,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        try:
            group_id = uuid.UUID(group_id_raw)
        except ValueError:
            raise ValidationError(message="Invalid group_id format.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            if db_file.owner_id != user_id:
                raise PermissionDeniedError(
                    message="Only the file owner can share the file.", ip=ip)

            group = db.query(Groups).filter(Groups.id == group_id).first()
            if not group:
                raise RecordNotFoundError(message="Group not found.", ip=ip)

            # Check if already shared with this group
            existing = db.query(FileGroupSharesModel).filter(
                FileGroupSharesModel.file_id == file_id,
                FileGroupSharesModel.group_id == group_id,
            ).first()
            if existing:
                raise ValidationError(message="File is already shared with this group.", ip=ip)

            # Count group members for response
            member_count = db.query(GroupMembers).filter(
                GroupMembers.group_id == group_id,
            ).count()

            share = FileGroupSharesModel(
                file_id=file_id,
                group_id=group_id,
                shared_by_user_id=user_id,
            )
            db.add(share)
            db.commit()
            db.refresh(share)

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="share_group",
            ip_address=ip,
            metadata={
                "group_id": str(group_id),
                "group_name": group.name,
            },
        )

        return {
            "file_id": file_id_encoded,
            "group_id": str(group_id),
            "group_name": group.name,
            "shared_with_count": member_count,
            "shared_at": share.shared_at.isoformat(),
        }

    def revoke_group_share(
        self,
        bearer: Bearer,
        file_id_encoded: str,
        group_id_raw: str,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        try:
            group_id = uuid.UUID(group_id_raw)
        except ValueError:
            raise ValidationError(message="Invalid group_id format.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            if db_file.owner_id != user_id:
                raise PermissionDeniedError(
                    message="Only the file owner can revoke sharing.", ip=ip)

            share = db.query(FileGroupSharesModel).filter(
                FileGroupSharesModel.file_id == file_id,
                FileGroupSharesModel.group_id == group_id,
            ).first()
            if not share:
                raise RecordNotFoundError(message="File is not shared with this group.", ip=ip)

            group = db.query(Groups).filter(Groups.id == group_id).first()

            db.delete(share)
            db.commit()

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="revoke_share_group",
            ip_address=ip,
            metadata={
                "group_id": str(group_id),
                "group_name": group.name if group else "",
            },
        )

        return {
            "status": "revoked",
            "file_id": file_id_encoded,
            "group_id": str(group_id),
        }

    def list_group_shares(
        self,
        bearer: Bearer,
        file_id_encoded: str,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", ip=ip)

            if db_file.owner_id != user_id:
                raise PermissionDeniedError(message="Only the file owner can view shares.", ip=ip)

            shares = (
                db.query(FileGroupSharesModel, Groups.name)
                .join(Groups, Groups.id == FileGroupSharesModel.group_id)
                .filter(FileGroupSharesModel.file_id == file_id)
                .all()
            )

            groups_list: list[dict[str, str | None]] = []
            for share, group_name in shares:
                groups_list.append({
                    "group_id": str(share.group_id),
                    "group_name": group_name,
                    "shared_at": share.shared_at.isoformat(),
                    "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
                })

            return {
                "file_id": file_id_encoded,
                "groups": groups_list,
            }
