import uuid

from core.errorhandel import AuthenticationError, ValidationError, RecordNotFoundError
from db.session import SessionLocal
from models.user.user_model import User
from models.group.groups_model import Groups
from schemas.IN.bearer import Bearer
from schemas.IN.files import SetStorageLimit
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class


class StorageLimitService:

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def set_group_limit(
        self,
        bearer: Bearer,
        body: SetStorageLimit,
        ip: str,
    ) -> dict[str, object]:
        self._resolve_user(bearer, ip)

        try:
            target_id = uuid.UUID(body.target_id)
        except ValueError:
            raise ValidationError(message="Invalid target_id format.", ip=ip)

        with SessionLocal() as db:
            group = db.query(Groups).filter(Groups.id == target_id).first()
            if not group:
                raise RecordNotFoundError(message="Group not found.", ip=ip)

            group.storage_limit_bytes = body.limit_bytes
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
        self._resolve_user(bearer, ip)

        try:
            target_id = uuid.UUID(body.target_id)
        except ValueError:
            raise ValidationError(message="Invalid target_id format.", ip=ip)

        with SessionLocal() as db:
            user = db.query(User).filter(User.id == target_id).first()
            if not user:
                raise RecordNotFoundError(message="User not found.", ip=ip)

            user.storage_limit_bytes = body.limit_bytes
            db.commit()

        return {
            "target_id": body.target_id,
            "target_type": "user",
            "limit_bytes": body.limit_bytes,
        }
