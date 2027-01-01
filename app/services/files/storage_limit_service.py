from services.audit import writer as audit
from services.audit.actions import AuditAction
import uuid
from typing import Any

from sqlalchemy import func

from core.errorhandel import AuthenticationError, ValidationError, RecordNotFoundError, PermissionDeniedError
from db.session import SessionLocal
from models.files.files import Files
from models.group.group_members_models import GroupMembers
from models.user.user_model import User
from models.group.groups_model import Groups
from schemas.IN.bearer import Bearer
from schemas.IN.files import SetStorageLimit, StorageUsageRequest
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.group.utils.get.group_id import GroupID
from services.permissions.coverage import require_coverage
from services.user.utils.get.user_id_corver import UserID


class StorageLimitService:

    def __init__(self) -> None:
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def set_group_limit(
        self,
        bearer: Bearer,
        body: SetStorageLimit,
        ip: str,
    ) -> dict[str, object]:
        self._resolve_user(bearer, ip)

        try:
            target_id = self.group_id_codec.decode(body.target_id)
        except Exception:
            raise ValidationError(message="Invalid target_id format.", extra={}, ip=ip)

        with SessionLocal() as db:
            group = db.query(Groups).filter(Groups.id == target_id).first()
            if not group:
                raise RecordNotFoundError(message="Group not found.", extra={}, ip=ip)

            group.storage_limit_bytes = body.limit_bytes
            audit.record(db, AuditAction.STORAGE_LIMIT_CHANGED, target_type="group", target_id=target_id,
                         group_id=target_id, details={"limit_bytes": body.limit_bytes})
            db.commit()

        return {
            "target_id": body.target_id,
            "target_type": "group",
            "limit_bytes": body.limit_bytes,
        }

    def set_user_limit(
        self,
        bearer: Bearer,
        body: SetStorageLimit,
        ip: str,
    ) -> dict[str, object]:
        actor_id = self._resolve_user(bearer, ip)

        try:
            target_id = self.user_id_codec.decode(body.target_id)
        except Exception:
            raise ValidationError(message="Invalid target_id format.", extra={}, ip=ip)

        require_coverage(ip, actor_id, user_id=target_id)

        with SessionLocal() as db:
            user = db.query(User).filter(User.id == target_id).first()
            if not user:
                raise RecordNotFoundError(message="User not found.", extra={}, ip=ip)

            user.storage_limit_bytes = body.limit_bytes
            audit.record(db, AuditAction.STORAGE_LIMIT_CHANGED, target=target_id,
                         details={"limit_bytes": body.limit_bytes})
            db.commit()

        return {
            "target_id": body.target_id,
            "target_type": "user",
            "limit_bytes": body.limit_bytes,
        }

    def get_usage(
        self,
        bearer: Bearer,
        body: StorageUsageRequest,
        ip: str,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)

        with SessionLocal() as db:
            if body.scope == "group":
                if not body.group_id:
                    raise ValidationError(message="group_id is required for group scope.", extra={}, ip=ip)
                try:
                    group_id = self.group_id_codec.decode(body.group_id)
                except Exception:
                    raise ValidationError(message="Invalid group_id format.", extra={}, ip=ip)

                membership = db.query(GroupMembers).filter(
                    GroupMembers.group_id == group_id,
                    GroupMembers.user_id == user_id,
                ).first()
                if not membership:
                    raise PermissionDeniedError(
                        message="You are not a member of this group.", extra={}, ip=ip)

                group = db.query(Groups).filter(Groups.id == group_id).first()
                if not group:
                    raise RecordNotFoundError(message="Group not found.", extra={}, ip=ip)

                used = db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                    Files.group_id == group_id,
                    Files.deleted_at.is_(None),
                ).scalar()

                return {
                    "scope": "group",
                    "target_id": body.group_id,
                    "used_bytes": int(used or 0),
                    "limit_bytes": group.storage_limit_bytes,
                }

            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                raise RecordNotFoundError(message="User not found.", extra={}, ip=ip)

            used = db.query(func.coalesce(func.sum(Files.size_bytes), 0)).filter(
                Files.owner_id == user_id,
                Files.deleted_at.is_(None),
            ).scalar()

            return {
                "scope": "private",
                "target_id": None,
                "used_bytes": int(used or 0),
                "limit_bytes": user.storage_limit_bytes,
            }
