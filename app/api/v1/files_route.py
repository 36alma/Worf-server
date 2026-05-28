from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi_limiter.depends import RateLimiter

from typing import Any
from core.errorhandel import AuthenticationError
from schemas.IN.bearer import Bearer
from schemas.IN.files import (
    UploadStart, UploadComplete, SetStorageLimit, FileDownload,
    FileMetadata, FileDelete, FileRestoreRequest, FilePermanentDeleteRequest,
    FileAuditLogRequest,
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
)
from services.files.storage_limit_service import StorageLimitService
from services.files.upload_service import FileUploadService
from services.files.garbage_collection_service import FileGarbageCollectionService
from services.files.audit_service import FileAuditService
from utils import GetIP

app = APIRouter(prefix="/v1/files", tags=["Files"])


class FileRoute:
    def __init__(self) -> None:
        self.upload_service = FileUploadService()
        self.limit_service = StorageLimitService()
        self.gc_service = FileGarbageCollectionService()
        self.audit_service = FileAuditService()
        self._register_routes()

    def _register_routes(self) -> None:
        @app.post(
            "/upload/start",
            response_model=UploadStartResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def upload_start(body: UploadStart, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_upload_start(body, request)

        @app.post(
            "/upload/complete",
            response_model=UploadCompleteResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def upload_complete(body: UploadComplete, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_upload_complete(body, request)

        @app.post(
            "/download/request",
            response_model=DownloadRequestResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def download_request(body: FileDownload, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_download_request(body, request)

        @app.get(
            "/dl/{download_token}",
            status_code=302,
            dependencies=[Depends(RateLimiter(times=5, minutes=1))],
        )
        def download_redirect(download_token: str, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_download_redirect(download_token, request)

        @app.post(
            "/metadata",
            response_model=FileMetadataResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def file_metadata(body: FileMetadata, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_metadata(body, request)

        @app.post(
            "/delete",
            response_model=FileDeleteResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def file_delete(body: FileDelete, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_delete(body, request)

        @app.post(
            "/storage/limit/group",
            response_model=SetStorageLimitResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def set_group_limit(body: SetStorageLimit, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_set_group_limit(body, request)

        @app.post(
            "/storage/limit/user",
            response_model=SetStorageLimitResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def set_user_limit(body: SetStorageLimit, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_set_user_limit(body, request)

        @app.get(
            "/trash",
            response_model=TrashListResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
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
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def file_restore(body: FileRestoreRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_restore(body, request)

        @app.post(
            "/permanent-delete",
            response_model=FilePermanentDeleteResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def file_permanent_delete(body: FilePermanentDeleteRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_file_permanent_delete(body, request)

        @app.post(
            "/audit/log",
            response_model=FileAuditLogResponse,
            dependencies=[Depends(RateLimiter(times=20, minutes=5))],
        )
        def audit_log(body: FileAuditLogRequest, request: Request):  # pyright: ignore[reportUnusedFunction]
            return self._handle_audit_log(body, request)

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

    def _handle_file_restore(self, body: FileRestoreRequest, request: Request) -> FileRestoreResponse:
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

    def _handle_audit_log(self, body: FileAuditLogRequest, request: Request) -> FileAuditLogResponse:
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

        from schemas.OUT.files import FileAuditLogEntry, AuditMetadataEntry

        return FileAuditLogResponse(
            items=[FileAuditLogEntry(**item) for item in items],
            total=total,
            offset=body.offset,
            limit=body.limit,
        )


file_route = FileRoute()
