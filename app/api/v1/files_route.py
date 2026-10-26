from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from utils.rate_limiter import rate_limit

from typing import Any
from core.errorhandel import AuthenticationError
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, SetStorageLimit, FileDownload,
    FileMetadata, FileDelete, FileRestoreRequest, FilePermanentDeleteRequest,
    FileAuditLogRequest, FileShareWithGroup, FileShareRevoke, FileShareGroupList,
    FileShareWithUser, FileShareUserRevoke, FileShareUserList,
    FileList, FileRename, FileMove, FileCopy,
    ShareLinkCreate, ShareLinkRevoke, ShareLinkList,
    FileStar, FileUnstar, StarredList, SharedWithMeList, StorageUsageRequest,
    FileShareWithGroupBulk,
)
from schemas.OUT.files import (
    UploadStartResponse,
    UploadCompleteResponse,
    SetStorageLimitResponse,
    DownloadRequestResponse,
    FileMetadataResponse,
    FileDeleteResponse,
    TrashListResponse,
    FileInTrashOut,
    FileRestoreResponse,
    FilePermanentDeleteResponse,
    FileAuditLogResponse,
    FileShareWithGroupResponse,
    FileShareRevokeResponse,
    FileShareGroupListResponse,
    FileShareWithUserResponse,
    FileShareUserRevokeResponse,
    FileShareUserListResponse,
    FileListEntry,
    FileListResponse,
    FileRenameResponse,
    FileMoveResponse,
    FileCopyResponse,
    ShareLinkCreateResponse,
    ShareLinkListResponse,
    ShareLinkRevokeResponse,
    StarResponse,
    StorageUsageResponse,
    FileShareGroupBulkResponse,
)
from schemas.OUT.folders import StarredListResponse, SharedWithMeListResponse, FolderListEntry
from services.files.storage_limit_service import StorageLimitService
from services.files.upload_service import FileUploadService
from services.files.garbage_collection_service import FileGarbageCollectionService
from services.files.audit_service import FileAuditService
from services.files.share_service import FileShareService
from services.files.file_mutation_service import FileMutationService
from services.files.share_link_service import ShareLinkService
from services.files.star_service import StarService
from services.files.shared_view_service import SharedViewService
from services.permissions import RequiredPermissions
from utils import GetIP

app = APIRouter(prefix="/v1/files", tags=["Files"])


class FileRoute:
    def __init__(self) -> None:
        self.upload_service = FileUploadService()
        self.limit_service = StorageLimitService()
        self.gc_service = FileGarbageCollectionService()
        self.audit_service = FileAuditService()
        self.share_service = FileShareService()
        self.mutation_service = FileMutationService()
        self.share_link_service = ShareLinkService()
        self.star_service = StarService()
        self.shared_view_service = SharedViewService()
        self._register_routes()

    def _register_routes(self) -> None:
        self._register_upload_routes()
        self._register_management_routes()
        self._register_trash_routes()
        self._register_share_routes()
        self._register_share_link_routes()
        self._register_star_routes()
        self._register_view_routes()

    def _register_upload_routes(self) -> None:
        @app.post("/upload/start", response_model=UploadStartResponse, dependencies=[Depends(rate_limit(20, 5))])
        def upload_start(body: UploadStart, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_upload_start(body, request)

        @app.post("/upload/complete", response_model=UploadCompleteResponse, dependencies=[Depends(rate_limit(20, 5))])
        def upload_complete(body: UploadComplete, request: Request, background_tasks: BackgroundTasks):  # pyright: ignore[reportUnusedFunction]
            return self._handle_upload_complete(body, request, background_tasks)

        @app.post("/download/request", response_model=DownloadRequestResponse, dependencies=[Depends(rate_limit(20, 5))])
        def download_request(body: FileDownload, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_download_request(body, request)

        @app.get("/dl/{download_token}", status_code=302, dependencies=[Depends(rate_limit(times=5, minutes=1))])
        def download_redirect(download_token: str, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_download_redirect(download_token, request)

        @app.get("/{file_id}/thumbnail", dependencies=[Depends(rate_limit(100, 5))])
        def get_thumbnail(file_id: str, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_get_derivative(file_id, "thumbnail", request)

        @app.get("/{file_id}/preview", dependencies=[Depends(rate_limit(30, 5))])
        def get_preview(file_id: str, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_get_derivative(file_id, "preview", request)

    def _register_management_routes(self) -> None:
        @app.post("/list", response_model=FileListResponse, dependencies=[Depends(rate_limit(100, 5))])
        def file_list(body: FileList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_list(body, request)

        @app.post("/metadata", response_model=FileMetadataResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_metadata(body: FileMetadata, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_metadata(body, request)

        @app.post("/delete", response_model=FileDeleteResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_delete(body: FileDelete, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_delete(body, request)

        @app.post("/rename", response_model=FileRenameResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_rename(body: FileRename, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_rename(body, request)

        @app.post("/move", response_model=FileMoveResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_move(body: FileMove, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_move(body, request)

        @app.post("/copy", response_model=FileCopyResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_copy(body: FileCopy, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_copy(body, request)

        @app.post("/storage/limit/group", response_model=SetStorageLimitResponse, dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions('files.storage.limit.group.set')
        def set_group_limit(user: SetStorageLimit, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_set_group_limit(user, request)

        @app.post("/storage/limit/user", response_model=SetStorageLimitResponse, dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions('files.storage.limit.user.set')
        def set_user_limit(user: SetStorageLimit, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_set_user_limit(user, request)

        @app.post("/storage/usage", response_model=StorageUsageResponse, dependencies=[Depends(rate_limit(20, 5))])
        def storage_usage(body: StorageUsageRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_storage_usage(body, request)

    def _register_trash_routes(self) -> None:
        @app.get("/trash", response_model=TrashListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def trash_list(  # pyright: ignore[reportUnusedFunction]
            request: Request, offset: int = 0, limit: int = 20,
        ):
            return self._handle_trash_list(request, offset, limit)

        @app.post("/restore", response_model=FileRestoreResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_restore(body: FileRestoreRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_restore(body, request)

        @app.post("/permanent-delete", response_model=FilePermanentDeleteResponse, dependencies=[Depends(rate_limit(20, 5))])
        def file_permanent_delete(body: FilePermanentDeleteRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_permanent_delete(body, request)

        @app.post("/audit/log", response_model=FileAuditLogResponse, dependencies=[Depends(rate_limit(20, 5))])
        def audit_log(body: FileAuditLogRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_audit_log(body, request)

    def _register_share_routes(self) -> None:
        @app.post("/share/group", response_model=FileShareWithGroupResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_with_group(body: FileShareWithGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_with_group(body, request)

        @app.post("/share/group/bulk", response_model=FileShareGroupBulkResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_with_group_bulk(body: FileShareWithGroupBulk, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_with_group_bulk(body, request)

        @app.post("/share/group/revoke", response_model=FileShareRevokeResponse, dependencies=[Depends(rate_limit(20, 5))])
        def revoke_group_share(body: FileShareRevoke, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_revoke_group_share(body, request)

        @app.post("/share/group/list", response_model=FileShareGroupListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def list_group_shares(body: FileShareGroupList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_list_group_shares(body, request)

        @app.post("/share/user", response_model=FileShareWithUserResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_with_user(body: FileShareWithUser, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_with_user(body, request)

        @app.post("/share/user/revoke", response_model=FileShareUserRevokeResponse, dependencies=[Depends(rate_limit(20, 5))])
        def revoke_user_share(body: FileShareUserRevoke, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_revoke_user_share(body, request)

        @app.post("/share/user/list", response_model=FileShareUserListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def list_user_shares(body: FileShareUserList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_list_user_shares(body, request)

    def _register_share_link_routes(self) -> None:
        @app.post("/share/link/create", response_model=ShareLinkCreateResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_link_create(body: ShareLinkCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_link_create(body, request)

        @app.post("/share/link/revoke", response_model=ShareLinkRevokeResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_link_revoke(body: ShareLinkRevoke, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_link_revoke(body, request)

        @app.post("/share/link/list", response_model=ShareLinkListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def share_link_list(body: ShareLinkList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_share_link_list(body, request)

        # Publikus, hitelesítés nélküli beváltás - szigorúbb rate limit, mint a
        # hitelesített végpontok, mert nincs single-use Redis token, ami
        # önmagában korlátozná az ismételt próbálkozásokat.
        @app.get("/shared/{token}", status_code=302, dependencies=[Depends(rate_limit(times=10, minutes=1))])
        def share_link_redeem(  # pyright: ignore[reportUnusedFunction]
            token: str, request: Request, x_share_password: str | None = Header(default=None),
        ):
            return self._handle_share_link_redeem(token, x_share_password, request)

    def _register_star_routes(self) -> None:
        @app.post("/star", response_model=StarResponse, dependencies=[Depends(rate_limit(20, 5))])
        def star_file(body: FileStar, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_star_file(body, request)

        @app.post("/unstar", response_model=StarResponse, dependencies=[Depends(rate_limit(20, 5))])
        def unstar_file(body: FileUnstar, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_unstar_file(body, request)

        @app.post("/starred/list", response_model=StarredListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def starred_list(body: StarredList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_starred_list(body, request)

    def _register_view_routes(self) -> None:
        @app.post("/shared-with-me/list", response_model=SharedWithMeListResponse, dependencies=[Depends(rate_limit(20, 5))])
        def shared_with_me_list(body: SharedWithMeList, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_shared_with_me_list(body, request)

    def _handle_upload_start(self, body: UploadStart, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.initiate_upload(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_upload_complete(
        self, body: UploadComplete, request: Request, background_tasks: BackgroundTasks
    ) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.complete_upload(
            bearer=body,
            body=body,
            ip=ip,
            background_tasks=background_tasks,
        )

    def _handle_download_request(self, body: FileDownload, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.request_download_token(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_download_redirect(self, download_token: str, request: Request):
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        presigned_url = self.upload_service.redeem_download_token(
            token=download_token,
            ip=ip,
        )

        return RedirectResponse(url=presigned_url, status_code=302)

    def _handle_get_derivative(self, file_id: str, kind: str, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        bearer_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not BearerValidation_Class(bearer=Bearer(Bearer=bearer_token), ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=bearer_token)

        result = self.upload_service.get_image_derivative(file_id, kind, user_id, ip)

        headers = {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=86400",
        }

        if not result["ready"]:
            return JSONResponse(status_code=202, content={"status": result["status"]}, headers=headers)

        return Response(content=result["data"], media_type="image/webp", headers=headers)

    def _handle_file_list(self, body: FileList, request: Request) -> FileListResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        items, total = self.upload_service.list_files(
            bearer=body,
            body=body,
            ip=ip,
        )

        return FileListResponse(
            items=[FileListEntry(**item) for item in items],
            total=total,
            offset=body.offset,
            limit=body.limit,
        )

    def _handle_file_metadata(self, body: FileMetadata, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.get_file_metadata(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_file_delete(self, body: FileDelete, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.delete_file(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_set_group_limit(self, body: SetStorageLimit, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.limit_service.set_group_limit(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_set_user_limit(self, body: SetStorageLimit, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.limit_service.set_user_limit(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_trash_list(self, request: Request, offset: int, limit: int) -> TrashListResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        bearer_token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not BearerValidation_Class(bearer=Bearer(Bearer=bearer_token), ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=bearer_token)

        items, total = self.gc_service.get_trash(
            user_id=user_id,
            offset=offset,
            limit=limit,
        )

        return TrashListResponse(
            items=[FileInTrashOut(**item) for item in items],
            total=total,
            offset=offset,
            limit=limit,
        )

    def _handle_file_restore(self, body: FileRestoreRequest,
                             request: Request) -> FileRestoreResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        from services.files.utils.get.files_id import FileID
        file_id_codec = FileID()

        try:
            file_id = file_id_codec.decode(body.file_id)
        except Exception:
            from core.errorhandel import ValidationError
            raise ValidationError("Invalid file ID.", ip=ip)

        result = self.gc_service.restore_file(
            file_id=file_id,
            user_id=user_id,
            ip=ip,
        )

        return FileRestoreResponse(**result)

    def _handle_file_permanent_delete(
        self, body: FilePermanentDeleteRequest, request: Request
    ) -> FilePermanentDeleteResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        from services.files.utils.get.files_id import FileID
        file_id_codec = FileID()

        try:
            file_id = file_id_codec.decode(body.file_id)
        except Exception:
            from core.errorhandel import ValidationError
            raise ValidationError("Invalid file ID.", ip=ip)

        self.gc_service.permanent_delete_file(
            file_id=file_id,
            user_id=user_id,
            ip=ip,
        )

        return FilePermanentDeleteResponse(
            status="permanently_deleted",
            file_id=body.file_id,
        )

    def _handle_audit_log(self, body: FileAuditLogRequest,
                          request: Request) -> FileAuditLogResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        user_id = AccessTokenUserID(ip=ip, access_token=body.Bearer)

        from services.files.utils.get.files_id import FileID
        file_id_codec = FileID()

        try:
            file_id = file_id_codec.decode(body.file_id)
        except Exception:
            from core.errorhandel import ValidationError
            raise ValidationError("Invalid file ID.", ip=ip)

        items, total = self.audit_service.get_audit_logs(
            file_id=file_id,
            requesting_user_id=user_id,
            offset=body.offset,
            limit=body.limit,
        )

        from schemas.OUT.files import FileAuditLogEntry

        return FileAuditLogResponse(
            items=[FileAuditLogEntry(**item) for item in items],
            total=total,
            offset=body.offset,
            limit=body.limit,
        )

    def _handle_share_with_group(self, body: FileShareWithGroup, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.share_with_group(
            bearer=body,
            file_id_encoded=body.file_id,
            group_id_raw=body.group_id,
            ip=ip,
            can_view=body.can_view,
            can_download=body.can_download,
            can_edit=body.can_edit,
            can_delete=body.can_delete,
            can_share=body.can_share,
            expiration_date=body.expiration_date,
        )

    def _handle_revoke_group_share(self, body: FileShareRevoke, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.revoke_group_share(
            bearer=body,
            file_id_encoded=body.file_id,
            group_id_raw=body.group_id,
            ip=ip,
        )

    def _handle_list_group_shares(self, body: FileShareGroupList, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.list_group_shares(
            bearer=body,
            file_id_encoded=body.file_id,
            ip=ip,
        )

    def _handle_share_with_user(self, body: FileShareWithUser, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.share_with_user(
            bearer=body,
            file_id_encoded=body.file_id,
            target_user_id_raw=body.target_user_id,
            ip=ip,
            can_view=body.can_view,
            can_download=body.can_download,
            can_edit=body.can_edit,
            can_delete=body.can_delete,
            can_share=body.can_share,
            expiration_date=body.expiration_date,
        )

    def _handle_revoke_user_share(self, body: FileShareUserRevoke, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.revoke_user_share(
            bearer=body,
            file_id_encoded=body.file_id,
            target_user_id_raw=body.target_user_id,
            ip=ip,
        )

    def _handle_list_user_shares(self, body: FileShareUserList, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.list_user_shares(
            bearer=body,
            file_id_encoded=body.file_id,
            ip=ip,
        )

    def _handle_file_rename(self, body: FileRename, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.mutation_service.rename_file(bearer=body, body=body, ip=ip)

    def _handle_file_move(self, body: FileMove, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.mutation_service.move_file(bearer=body, body=body, ip=ip)

    def _handle_file_copy(self, body: FileCopy, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.mutation_service.copy_file(bearer=body, body=body, ip=ip)

    def _handle_share_link_create(self, body: ShareLinkCreate, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_link_service.create_share_link(bearer=body, body=body, ip=ip)

    def _handle_share_link_revoke(self, body: ShareLinkRevoke, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_link_service.revoke_share_link(bearer=body, body=body, ip=ip)

    def _handle_share_link_list(self, body: ShareLinkList, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_link_service.list_share_links(bearer=body, body=body, ip=ip)

    def _handle_share_link_redeem(
        self, token: str, password: str | None, request: Request,
    ):
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        presigned_url = self.share_link_service.redeem_share_link(
            token=token, password=password, ip=ip)

        return RedirectResponse(url=presigned_url, status_code=302)

    def _handle_storage_usage(self, body: StorageUsageRequest, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.limit_service.get_usage(bearer=body, body=body, ip=ip)

    def _handle_share_with_group_bulk(self, body: FileShareWithGroupBulk, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.share_with_group_bulk(
            bearer=body,
            file_ids_encoded=body.file_ids,
            group_id_raw=body.group_id,
            ip=ip,
            can_view=body.can_view,
            can_download=body.can_download,
            can_edit=body.can_edit,
            can_delete=body.can_delete,
            can_share=body.can_share,
            expiration_date=body.expiration_date,
        )

    def _handle_star_file(self, body: FileStar, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.star_service.star_file(bearer=body, file_id_encoded=body.file_id, ip=ip)

    def _handle_unstar_file(self, body: FileUnstar, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.star_service.unstar_file(bearer=body, file_id_encoded=body.file_id, ip=ip)

    def _handle_starred_list(self, body: StarredList, request: Request) -> StarredListResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        result = self.star_service.list_starred(
            bearer=body, offset=body.offset, limit=body.limit, ip=ip)

        return StarredListResponse(
            files=[FileListEntry(**item) for item in result["files"]],
            folders=[FolderListEntry(**item) for item in result["folders"]],
            file_total=result["file_total"],
            folder_total=result["folder_total"],
            offset=body.offset,
            limit=body.limit,
        )

    def _handle_shared_with_me_list(
        self, body: SharedWithMeList, request: Request,
    ) -> SharedWithMeListResponse:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        result = self.shared_view_service.list_shared_with_me(
            bearer=body, offset=body.offset, limit=body.limit, ip=ip)

        return SharedWithMeListResponse(
            files=[FileListEntry(**item) for item in result["files"]],
            folders=[FolderListEntry(**item) for item in result["folders"]],
            file_total=result["file_total"],
            folder_total=result["folder_total"],
            offset=body.offset,
            limit=body.limit,
        )


file_route = FileRoute()
