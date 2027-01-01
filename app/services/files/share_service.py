from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
import uuid
from typing import Any

from fastapi import HTTPException

from db.session import SessionLocal
from models.files.files import Files
from models.files.files_shares import FileSharesModel
from models.files.file_group_shares import FileGroupSharesModel
from models.group.group_members_models import GroupMembers
from models.group.groups_model import Groups
from models.user.user_model import User
from core.errorhandel import AuthenticationError, PermissionDeniedError, RecordNotFoundError, ValidationError
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from schemas.IN.bearer import Bearer
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID
from services.files import access_control
from services.files.access_control import Capability
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID


class FileShareService:

    def __init__(self) -> None:
        self.file_id_codec = FileID()
        self.group_id_codec = GroupID()
        self.user_id_codec = UserID()
        self.audit = FileAuditService()

    def _resolve_user(
        self, bearer: Bearer | None, ip: str, user_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        # MCP tool hívásoknál nincs nyers JWT (a BearerAuthASGIMiddleware már
        # validálta a tokent és feloldotta a user_id-t) - ilyenkor a hívó egy
        # már validált user_id-t ad át, és a bearer-alapú útvonal kimarad.
        if user_id is not None:
            return user_id
        if bearer is None or not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    @staticmethod
    def _parse_expiration(expiration_date: str | None, ip: str) -> datetime.datetime | None:
        if not expiration_date:
            return None
        try:
            return datetime.datetime.fromisoformat(expiration_date)
        except ValueError:
            raise ValidationError(message="Invalid expiration_date format.", extra={}, ip=ip)

    @staticmethod
    def _assert_can_manage_share(
        db: Any, db_file: Files, user_id: uuid.UUID, ip: str,
        requested_flags: dict[str, bool] | None = None,
    ) -> None:
        """Csak a tulajdonos VAGY egy `can_share` joggal (közvetlenül vagy
        örökölve) rendelkező felhasználó hozhat létre/vonhat vissza megosztást.
        Ha `requested_flags` meg van adva (megosztás létrehozásakor), a delegáló
        csak olyan flag-eket adhat tovább, amik a saját effektív jogköre
        részhalmazai (jogosultság-eszkaláció megakadályozása)."""
        if access_control.owns(db, db_file, user_id):
            return
        effective = access_control.file_effective_capabilities(db, db_file, user_id)
        if requested_flags is not None:
            access_control.assert_can_delegate(effective, requested_flags, ip)
        elif Capability.SHARE not in effective:
            raise PermissionDeniedError(
                message="You do not have permission to manage sharing for this file.", extra={}, ip=ip)

    def share_with_group(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        group_id_raw: str,
        ip: str,
        can_view: bool = True,
        can_download: bool = True,
        can_edit: bool = False,
        can_delete: bool = False,
        can_share: bool = False,
        expiration_date: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        try:
            group_id = self.group_id_codec.decode(group_id_raw)
        except Exception:
            raise ValidationError(message="Invalid group_id format.", extra={}, ip=ip)

        expires_at = self._parse_expiration(expiration_date, ip)
        requested_flags = {
            Capability.VIEW.value: can_view,
            Capability.DOWNLOAD.value: can_download,
            Capability.EDIT.value: can_edit,
            Capability.DELETE.value: can_delete,
            Capability.SHARE.value: can_share,
        }

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip, requested_flags)

            group = db.query(Groups).filter(Groups.id == group_id).first()
            if not group:
                raise RecordNotFoundError(message="Group not found.", extra={}, ip=ip)
            if not access_control.is_group_member(db, group_id, user_id):
                raise PermissionDeniedError(message="You are not a member of this group.", extra={}, ip=ip)

            existing = db.query(FileGroupSharesModel).filter(
                FileGroupSharesModel.file_id == file_id,
                FileGroupSharesModel.group_id == group_id,
            ).first()
            if existing:
                raise ValidationError(message="File is already shared with this group.", extra={}, ip=ip)

            group_name = group.name
            member_count = db.query(GroupMembers).filter(
                GroupMembers.group_id == group_id,
            ).count()

            share = FileGroupSharesModel(
                file_id=file_id,
                group_id=group_id,
                shared_by_user_id=user_id,
                can_view=can_view,
                can_download=can_download,
                can_edit=can_edit,
                can_delete=can_delete,
                can_share=can_share,
                expiration_date=expires_at,
            )
            db.add(share)
            audit.record(db, AuditAction.SHARE_GRANTED, target_type="file", target_id=file_id,
                         group_id=group_id)
            db.commit()
            db.refresh(share)

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="share_group",
            ip_address=ip,
            metadata={
                "group_id": str(group_id),
                "group_name": group_name,
            },
        )

        return {
            "file_id": file_id_encoded,
            "group_id": self.group_id_codec.encode(group_id),
            "group_name": group_name,
            "can_view": share.can_view,
            "can_download": share.can_download,
            "can_edit": share.can_edit,
            "can_delete": share.can_delete,
            "can_share": share.can_share,
            "shared_with_count": member_count,
            "shared_at": share.shared_at.isoformat(),
            "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
        }

    def share_with_group_bulk(
        self,
        bearer: Bearer,
        file_ids_encoded: list[str],
        group_id_raw: str,
        ip: str,
        can_view: bool = True,
        can_download: bool = True,
        can_edit: bool = False,
        can_delete: bool = False,
        can_share: bool = False,
        expiration_date: str | None = None,
    ) -> dict[str, Any]:
        """Best-effort tömeges megosztás: minden `file_id`-t önállóan próbál
        megosztani, és a hibás elemeket nem szakítja meg a kötegben - a
        sikeres és sikertelen elemeket külön listázza a válaszban, ugyanúgy,
        ahogy az egyes `share_with_group` hívás egy fájlra hibázna (nem az
        egész kérésre)."""
        succeeded: list[str] = []
        failed: list[dict[str, str]] = []

        for file_id_encoded in file_ids_encoded:
            try:
                self.share_with_group(
                    bearer=bearer,
                    file_id_encoded=file_id_encoded,
                    group_id_raw=group_id_raw,
                    ip=ip,
                    can_view=can_view,
                    can_download=can_download,
                    can_edit=can_edit,
                    can_delete=can_delete,
                    can_share=can_share,
                    expiration_date=expiration_date,
                )
                succeeded.append(file_id_encoded)
            except HTTPException as exc:
                failed.append({"file_id": file_id_encoded, "reason": str(exc.detail)})

        return {
            "group_id": group_id_raw,
            "succeeded": succeeded,
            "failed": failed,
        }

    def revoke_group_share(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        group_id_raw: str,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        try:
            group_id = self.group_id_codec.decode(group_id_raw)
        except Exception:
            raise ValidationError(message="Invalid group_id format.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip)

            share = db.query(FileGroupSharesModel).filter(
                FileGroupSharesModel.file_id == file_id,
                FileGroupSharesModel.group_id == group_id,
            ).first()
            if not share:
                raise RecordNotFoundError(message="File is not shared with this group.", extra={}, ip=ip)

            group = db.query(Groups).filter(Groups.id == group_id).first()
            group_name = group.name if group else ""

            db.delete(share)
            audit.record(db, AuditAction.SHARE_REVOKED, target_type="file", target_id=file_id,
                         group_id=group_id)
            db.commit()

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="revoke_share_group",
            ip_address=ip,
            metadata={
                "group_id": str(group_id),
                "group_name": group_name,
            },
        )

        return {
            "status": "revoked",
            "file_id": file_id_encoded,
            "group_id": self.group_id_codec.encode(group_id),
        }

    def list_group_shares(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip)

            shares = (
                db.query(FileGroupSharesModel, Groups.name)
                .join(Groups, Groups.id == FileGroupSharesModel.group_id)
                .filter(FileGroupSharesModel.file_id == file_id)
                .all()
            )

            groups_list: list[dict[str, Any]] = []
            for share, group_name in shares:
                groups_list.append({
                    "group_id": self.group_id_codec.encode(share.group_id),
                    "group_name": group_name,
                    "can_view": share.can_view,
                    "can_download": share.can_download,
                    "can_edit": share.can_edit,
                    "can_delete": share.can_delete,
                    "can_share": share.can_share,
                    "shared_at": share.shared_at.isoformat(),
                    "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
                })

            return {
                "file_id": file_id_encoded,
                "groups": groups_list,
            }

    def share_with_user(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        target_user_id_raw: str,
        ip: str,
        can_view: bool = True,
        can_download: bool = True,
        can_edit: bool = False,
        can_delete: bool = False,
        can_share: bool = False,
        expiration_date: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        try:
            target_user_id = self.user_id_codec.decode(target_user_id_raw)
        except Exception:
            raise ValidationError(message="Invalid target_user_id format.", extra={}, ip=ip)

        expires_at = self._parse_expiration(expiration_date, ip)
        requested_flags = {
            Capability.VIEW.value: can_view,
            Capability.DOWNLOAD.value: can_download,
            Capability.EDIT.value: can_edit,
            Capability.DELETE.value: can_delete,
            Capability.SHARE.value: can_share,
        }

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip, requested_flags)

            target_user = db.query(User).filter(User.id == target_user_id).first()
            if not target_user:
                raise RecordNotFoundError(message="User not found.", extra={}, ip=ip)

            existing = db.query(FileSharesModel).filter(
                FileSharesModel.file_id == file_id,
                FileSharesModel.shared_with_user_id == target_user_id,
            ).first()
            if existing:
                raise ValidationError(message="File is already shared with this user.", extra={}, ip=ip)

            share = FileSharesModel(
                file_id=file_id,
                shared_with_user_id=target_user_id,
                shared_by_user_id=user_id,
                can_view=can_view,
                can_download=can_download,
                can_edit=can_edit,
                can_delete=can_delete,
                can_share=can_share,
                expiration_date=expires_at,
            )
            db.add(share)
            audit.record(db, AuditAction.SHARE_GRANTED, target=target_user_id,
                         details={"resource_type": "file", "resource_id": str(file_id)})
            db.commit()
            db.refresh(share)

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="share_user",
            ip_address=ip,
            metadata={"target_user_id": str(target_user_id)},
        )

        return {
            "file_id": file_id_encoded,
            "target_user_id": target_user_id_raw,
            "can_view": share.can_view,
            "can_download": share.can_download,
            "can_edit": share.can_edit,
            "can_delete": share.can_delete,
            "can_share": share.can_share,
            "shared_at": share.shared_at.isoformat(),
            "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
        }

    def revoke_user_share(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        target_user_id_raw: str,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        try:
            target_user_id = self.user_id_codec.decode(target_user_id_raw)
        except Exception:
            raise ValidationError(message="Invalid target_user_id format.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip)

            share = db.query(FileSharesModel).filter(
                FileSharesModel.file_id == file_id,
                FileSharesModel.shared_with_user_id == target_user_id,
            ).first()
            if not share:
                raise RecordNotFoundError(message="File is not shared with this user.", extra={}, ip=ip)

            db.delete(share)
            audit.record(db, AuditAction.SHARE_REVOKED, target=target_user_id,
                         details={"resource_type": "file", "resource_id": str(file_id)})
            db.commit()

        self.audit.log_action(
            file_id=file_id,
            user_id=user_id,
            action="revoke_share_user",
            ip_address=ip,
            metadata={"target_user_id": str(target_user_id)},
        )

        return {
            "status": "revoked",
            "file_id": file_id_encoded,
            "target_user_id": target_user_id_raw,
        }

    def list_user_shares(
        self,
        bearer: Bearer | None,
        file_id_encoded: str,
        ip: str,
        user_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip, user_id)

        try:
            file_id = self.file_id_codec.decode(file_id_encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

        with SessionLocal() as db:
            db_file = db.query(Files).filter(Files.id == file_id).first()
            if not db_file:
                raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)

            self._assert_can_manage_share(db, db_file, user_id, ip)

            shares = db.query(FileSharesModel).filter(
                FileSharesModel.file_id == file_id,
            ).all()

            users_list: list[dict[str, Any]] = []
            for share in shares:
                users_list.append({
                    "user_id": self.user_id_codec.encode(share.shared_with_user_id),
                    "can_view": share.can_view,
                    "can_download": share.can_download,
                    "can_edit": share.can_edit,
                    "can_delete": share.can_delete,
                    "can_share": share.can_share,
                    "shared_at": share.shared_at.isoformat(),
                    "expiration_date": share.expiration_date.isoformat() if share.expiration_date else None,
                })

            return {
                "file_id": file_id_encoded,
                "users": users_list,
            }
