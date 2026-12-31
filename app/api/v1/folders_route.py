from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit

from typing import Any
from core.errorhandel import AuthenticationError, ValidationError
from schemas.IN.bearer import Bearer
from schemas.IN.folders import (
    FolderCreate, FolderRename, FolderMove, FolderMetadataRequest, FolderList,
    FolderDelete, FolderRestoreRequest, FolderPermanentDeleteRequest, FolderAuditLogRequest,
    FolderShareWithUser, FolderShareUserRevoke, FolderShareUserList,
    FolderShareWithGroup, FolderShareGroupRevoke, FolderShareGroupList,
    FolderStar, FolderUnstar, FolderCopy, FolderShareTargets,
)
from schemas.OUT.folders import (
    FolderCreateResponse, FolderRenameResponse, FolderMoveResponse, FolderMetadataResponse,
    FolderListResponse, FolderListEntry, FolderDeleteResponse,
    FolderTrashListResponse, FolderInTrashOut, FolderRestoreResponse,
    FolderPermanentDeleteResponse, FolderAuditLogResponse, FolderAuditLogEntry,
    FolderShareWithUserResponse, FolderShareUserRevokeResponse, FolderShareUserListResponse,
    FolderShareWithGroupResponse, FolderShareGroupRevokeResponse, FolderShareGroupListResponse,
    FolderStarResponse, FolderCopyResponse,
    FolderShareGroupTargetsResponse, FolderShareUserTargetsResponse,
)
from schemas.OUT.files import FileListEntry
from services.files.folder_service import FolderService
from services.files.folder_copy_service import FolderCopyService
from services.files.share_target_service import FileShareTargetService
from services.files.audit_service import FileAuditService
from services.files.star_service import StarService
from services.files.utils.get.folders_id import FolderID
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from utils import GetIP

app = APIRouter(prefix="/v1/folders", tags=["Folders"])


class FolderRoute:
    def __init__(self) -> None:
        self.folder_service = FolderService()
        self.copy_service = FolderCopyService()
        self.audit_service = FileAuditService()
        self.star_service = StarService()
        self.share_target_service = FileShareTargetService()
        self.folder_id_codec = FolderID()
        self._register_routes()

    def _register_routes(self) -> None:
        self._register_crud_routes()
        self._register_trash_routes()
        self._register_share_routes()
        self._register_star_routes()

    def _register_crud_routes(self) -> None:
        @app.post("/create", response_model=FolderCreateResponse, dependencies=[Depends(rate_limit(200, 5))])
        def folder_create(body: FolderCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_create(body, request)

        @app.post("/rename", response_model=FolderRenameResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_rename(body: FolderRename, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_rename(body, request)

        @app.post("/move", response_model=FolderMoveResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_move(body: FolderMove, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_move(body, request)

        @app.post("/copy", response_model=FolderCopyResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_copy(body: FolderCopy, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_copy(body, request)

        @app.post("/metadata", response_model=FolderMetadataResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_metadata(body: FolderMetadataRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_metadata(body, request)

        @app.post("/list", response_model=FolderListResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_list(body: FolderList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_list(body, request)

        @app.post("/delete", response_model=FolderDeleteResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_delete(body: FolderDelete, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_delete(body, request)

    def _register_trash_routes(self) -> None:
        @app.get("/trash", response_model=FolderTrashListResponse, dependencies=[Depends(rate_limit(200, 5))])
        def folder_trash_list(  # pyright: ignore[reportUnusedFunction]
            request: Request, offset: int = 0, limit: int = 20,
        ):
            return self._handle_trash_list(request, offset, limit)

        @app.post("/restore", response_model=FolderRestoreResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_restore(body: FolderRestoreRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_restore(body, request)

        @app.post("/permanent-delete", response_model=FolderPermanentDeleteResponse, dependencies=[Depends(rate_limit(1000, 5))])
        def folder_permanent_delete(body: FolderPermanentDeleteRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_permanent_delete(body, request)

        @app.post("/audit/log", response_model=FolderAuditLogResponse, dependencies=[Depends(rate_limit(200, 5))])
        def folder_audit_log(body: FolderAuditLogRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_audit_log(body, request)

    def _register_share_routes(self) -> None:
        @app.post("/share/group/targets", response_model=FolderShareGroupTargetsResponse, dependencies=[Depends(rate_limit(200, 5))])
        def share_group_targets(body: FolderShareTargets, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_group_targets(body, request)

        @app.post("/share/user/targets", response_model=FolderShareUserTargetsResponse, dependencies=[Depends(rate_limit(200, 5))])
        def share_user_targets(body: FolderShareTargets, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_user_targets(body, request)

        @app.post("/share/user", response_model=FolderShareWithUserResponse, dependencies=[Depends(rate_limit(200, 5))])
        def share_with_user(body: FolderShareWithUser, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_with_user(body, request)

        @app.post("/share/user/revoke", response_model=FolderShareUserRevokeResponse, dependencies=[Depends(rate_limit(200, 5))])
        def revoke_user_share(body: FolderShareUserRevoke, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_revoke_user_share(body, request)

        @app.post("/share/user/list", response_model=FolderShareUserListResponse, dependencies=[Depends(rate_limit(200, 5))])
        def list_user_shares(body: FolderShareUserList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_list_user_shares(body, request)

        @app.post("/share/group", response_model=FolderShareWithGroupResponse, dependencies=[Depends(rate_limit(200, 5))])
        def share_with_group(body: FolderShareWithGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_with_group(body, request)

        @app.post("/share/group/revoke", response_model=FolderShareGroupRevokeResponse, dependencies=[Depends(rate_limit(200, 5))])
        def revoke_group_share(body: FolderShareGroupRevoke, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_revoke_group_share(body, request)

        @app.post("/share/group/list", response_model=FolderShareGroupListResponse, dependencies=[Depends(rate_limit(200, 5))])
        def list_group_shares(body: FolderShareGroupList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_list_group_shares(body, request)

    def _register_star_routes(self) -> None:
        @app.post("/star", response_model=FolderStarResponse, dependencies=[Depends(rate_limit(200, 5))])
        def star_folder(body: FolderStar, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_star_folder(body, request)

        @app.post("/unstar", response_model=FolderStarResponse, dependencies=[Depends(rate_limit(200, 5))])
        def unstar_folder(body: FolderUnstar, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_unstar_folder(body, request)

    # ------------------------------------------------------------------

    def _handle_create(self, body: FolderCreate, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.create_folder(bearer=body, body=body, ip=ip)

    def _handle_rename(self, body: FolderRename, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.rename_folder(bearer=body, body=body, ip=ip)

    def _handle_move(self, body: FolderMove, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.move_folder(bearer=body, body=body, ip=ip)

    def _handle_copy(self, body: FolderCopy, request: Request) -> Any:
        ip = GetIP(request)
        return self.copy_service.copy_folder(bearer=body, body=body, ip=ip)

    def _handle_metadata(self, body: FolderMetadataRequest, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.get_folder_metadata(bearer=body, body=body, ip=ip)

    def _handle_list(self, body: FolderList, request: Request) -> FolderListResponse:
        ip = GetIP(request)
        result = self.folder_service.list_folder_contents(bearer=body, body=body, ip=ip)
        return FolderListResponse(
            folder_id=result["folder_id"],
            subfolders=[FolderListEntry(**item) for item in result["subfolders"]],
            files=[FileListEntry(**item) for item in result["files"]],
            subfolder_total=result["subfolder_total"],
            file_total=result["file_total"],
            offset=result["offset"],
            limit=result["limit"],
        )

    def _handle_delete(self, body: FolderDelete, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.delete_folder(bearer=body, body=body, ip=ip)

    def _handle_trash_list(self, request: Request, offset: int, limit: int) -> FolderTrashListResponse:
        ip = GetIP(request)

        bearer_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not BearerValidation_Class(bearer=Bearer(Bearer=bearer_token), ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=bearer_token)

        items, total = self.folder_service.get_folder_trash(
            user_id=user_id, offset=offset, limit=limit,
        )
        return FolderTrashListResponse(
            items=[FolderInTrashOut(**item) for item in items],
            total=total, offset=offset, limit=limit,
        )

    def _handle_restore(self, body: FolderRestoreRequest, request: Request) -> FolderRestoreResponse:
        ip = GetIP(request)

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        try:
            folder_id = self.folder_id_codec.decode(body.folder_id)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        result = self.folder_service.restore_folder(folder_id=folder_id, user_id=user_id, ip=ip)
        return FolderRestoreResponse(**result)

    def _handle_permanent_delete(
        self, body: FolderPermanentDeleteRequest, request: Request,
    ) -> FolderPermanentDeleteResponse:
        ip = GetIP(request)

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        try:
            folder_id = self.folder_id_codec.decode(body.folder_id)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        self.folder_service.permanent_delete_folder(folder_id=folder_id, user_id=user_id, ip=ip)

        return FolderPermanentDeleteResponse(status="permanently_deleted", folder_id=body.folder_id)

    def _handle_audit_log(self, body: FolderAuditLogRequest, request: Request) -> FolderAuditLogResponse:
        ip = GetIP(request)

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        try:
            folder_id = self.folder_id_codec.decode(body.folder_id)
        except Exception:
            raise ValidationError(message="Invalid folder ID.", extra={}, ip=ip)

        items, total = self.audit_service.get_folder_audit_logs(
            folder_id=folder_id, requesting_user_id=user_id,
            offset=body.offset, limit=body.limit,
        )
        return FolderAuditLogResponse(
            items=[FolderAuditLogEntry(**item) for item in items],
            total=total, offset=body.offset, limit=body.limit,
        )

    def _handle_share_group_targets(self, body: FolderShareTargets, request: Request) -> Any:
        ip = GetIP(request)
        return self.share_target_service.list_folder_group_targets(
            bearer=body, folder_id_encoded=body.folder_id, ip=ip,
        )

    def _handle_share_user_targets(self, body: FolderShareTargets, request: Request) -> Any:
        ip = GetIP(request)
        return self.share_target_service.list_folder_user_targets(
            bearer=body, folder_id_encoded=body.folder_id, ip=ip,
        )

    def _handle_share_with_user(self, body: FolderShareWithUser, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.share_folder_with_user(
            bearer=body, folder_id_encoded=body.folder_id,
            target_user_id_raw=body.target_user_id, ip=ip,
            can_view=body.can_view, can_download=body.can_download,
            can_upload=body.can_upload, can_edit=body.can_edit,
            can_delete=body.can_delete, can_share=body.can_share,
            expiration_date=body.expiration_date,
        )

    def _handle_revoke_user_share(self, body: FolderShareUserRevoke, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.revoke_folder_user_share(
            bearer=body, folder_id_encoded=body.folder_id,
            target_user_id_raw=body.target_user_id, ip=ip,
        )

    def _handle_list_user_shares(self, body: FolderShareUserList, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.list_folder_user_shares(
            bearer=body, folder_id_encoded=body.folder_id, ip=ip,
        )

    def _handle_share_with_group(self, body: FolderShareWithGroup, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.share_folder_with_group(
            bearer=body, folder_id_encoded=body.folder_id, group_id_raw=body.group_id, ip=ip,
            can_view=body.can_view, can_download=body.can_download,
            can_upload=body.can_upload, can_edit=body.can_edit,
            can_delete=body.can_delete, can_share=body.can_share,
            expiration_date=body.expiration_date,
        )

    def _handle_revoke_group_share(self, body: FolderShareGroupRevoke, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.revoke_folder_group_share(
            bearer=body, folder_id_encoded=body.folder_id, group_id_raw=body.group_id, ip=ip,
        )

    def _handle_list_group_shares(self, body: FolderShareGroupList, request: Request) -> Any:
        ip = GetIP(request)
        return self.folder_service.list_folder_group_shares(
            bearer=body, folder_id_encoded=body.folder_id, ip=ip,
        )

    def _handle_star_folder(self, body: FolderStar, request: Request) -> Any:
        ip = GetIP(request)
        return self.star_service.star_folder(bearer=body, folder_id_encoded=body.folder_id, ip=ip)

    def _handle_unstar_folder(self, body: FolderUnstar, request: Request) -> Any:
        ip = GetIP(request)
        return self.star_service.unstar_folder(
            bearer=body, folder_id_encoded=body.folder_id, ip=ip)


folder_route = FolderRoute()
