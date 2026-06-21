from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from utils.rate_limiter import rate_limit

from typing import Any
from core.errorhandel import AuthenticationError
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, SetStorageLimit, FileDownload,
    FileMetadata, FileDelete, FileRestoreRequest, FilePermanentDeleteRequest,
    FileAuditLogRequest, FileShare, FileShareWithGroup, FileShareRevoke, FileShareGroupList,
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
)
from services.files.storage_limit_service import StorageLimitService
from services.files.upload_service import FileUploadService
from services.files.garbage_collection_service import FileGarbageCollectionService
from services.files.audit_service import FileAuditService
from services.files.share_service import FileShareService
from utils import GetIP

app = APIRouter(prefix="/v1/files", tags=["Files"])


class FileRoute:
    def __init__(self) -> None:
        self.upload_service = FileUploadService()
        self.limit_service = StorageLimitService()
        self.gc_service = FileGarbageCollectionService()
        self.audit_service = FileAuditService()
        self.share_service = FileShareService()
        self._register_routes()

    def _register_routes(self) -> None:
        @app.post(
            "/upload/start",
            response_model=UploadStartResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def upload_start(body: UploadStart, request: Request):
            return self._handle_upload_start(body, request)

        @app.post(
            "/upload/complete",
            response_model=UploadCompleteResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def upload_complete(body: UploadComplete, request: Request):
            return self._handle_upload_complete(body, request)

        @app.post(
            "/download/request",
            response_model=DownloadRequestResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def download_request(body: FileDownload, request: Request):
            return self._handle_download_request(body, request)

        @app.get(
            "/dl/{download_token}",
            status_code=302,
            dependencies=[Depends(rate_limit(times=5, minutes=1))],
        )
        # pyright: ignore[reportUnusedFunction]
        def download_redirect(download_token: str, request: Request):
            return self._handle_download_redirect(download_token, request)

        @app.post(
            "/metadata",
            response_model=FileMetadataResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def file_metadata(body: FileMetadata, request: Request):
            return self._handle_file_metadata(body, request)

        @app.post(
            "/delete",
            response_model=FileDeleteResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def file_delete(body: FileDelete, request: Request):
            return self._handle_file_delete(body, request)

        @app.post(
            "/storage/limit/group",
            response_model=SetStorageLimitResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def set_group_limit(body: SetStorageLimit, request: Request):
            return self._handle_set_group_limit(body, request)

        @app.post(
            "/storage/limit/user",
            response_model=SetStorageLimitResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def set_user_limit(body: SetStorageLimit, request: Request):
            return self._handle_set_user_limit(body, request)

        @app.get(
            "/trash",
            response_model=TrashListResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        def trash_list(  # pyright: ignore[reportUnusedFunction]
            request: Request,
            offset: int = 0,
            limit: int = 20,
        ):
            return self._handle_trash_list(request, offset, limit)

        @app.post(
            "/restore",
            response_model=FileRestoreResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def file_restore(body: FileRestoreRequest, request: Request):
            return self._handle_file_restore(body, request)

        @app.post(
            "/permanent-delete",
            response_model=FilePermanentDeleteResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def file_permanent_delete(body: FilePermanentDeleteRequest, request: Request):
            return self._handle_file_permanent_delete(body, request)

        @app.post(
            "/audit/log",
            response_model=FileAuditLogResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def audit_log(body: FileAuditLogRequest, request: Request):
            return self._handle_audit_log(body, request)

        @app.post(
            "/share/group",
            response_model=FileShareWithGroupResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def share_with_group(body: FileShareWithGroup, request: Request):
            return self._handle_share_with_group(body, request)

        @app.post(
            "/share/group/revoke",
            response_model=FileShareRevokeResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def revoke_group_share(body: FileShareRevoke, request: Request):
            return self._handle_revoke_group_share(body, request)

        @app.post(
            "/share/group/list",
            response_model=FileShareGroupListResponse,
            dependencies=[Depends(rate_limit(20, 5))],
        )
        # pyright: ignore[reportUnusedFunction]
        def list_group_shares(body: FileShareGroupList, request: Request):
            return self._handle_list_group_shares(body, request)

    def _handle_upload_start(self, body: UploadStart, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.initiate_upload(
            bearer=body,
            body=body,
            ip=ip,
        )

    def _handle_upload_complete(self, body: UploadComplete, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.upload_service.complete_upload(
            bearer=body,
            body=body,
            ip=ip,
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

    def _handel_share(self, body: FileShare, request: Request):
        ip = GetIP(request=request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        from services.auth.token.access.accessuserid import AccessTokenUserID
        from services.auth.token.bearer import BearerValidation_Class

        if not BearerValidation_Class(bearer=body, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", ip=ip)
        AccessTokenUserID(ip=ip, access_token=body.Bearer)

    def _handle_share_with_group(self, body: FileShareWithGroup, request: Request) -> Any:
        ip = GetIP(request)
        if not ip:
            raise AuthenticationError(message="IP not found", ip=False)

        return self.share_service.share_with_group(
            bearer=body,
            file_id_encoded=body.file_id,
            group_id_raw=body.group_id,
            ip=ip,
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


file_route = FileRoute()
