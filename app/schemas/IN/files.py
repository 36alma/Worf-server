from typing import Optional

from schemas.IN.bearer import Bearer


class UploadStart(Bearer):
    filename: str
    mime_type: str
    scope: str
    group_id: Optional[str] = None


class UploadComplete(Bearer):
    upload_id: str
    file_id: str
    original_name: str


class SetStorageLimit(Bearer):
    target_id: str
    limit_bytes: Optional[int] = None
    scope: str  # "group" | "user"


class FileDownload(Bearer):
    file_id: str


class FileMetadata(Bearer):
    file_id: str


class FileDelete(Bearer):
    file_id: str


class FileRestoreRequest(Bearer):
    file_id: str


class FilePermanentDeleteRequest(Bearer):
    file_id: str


class FileAuditLogRequest(Bearer):
    file_id: str
    offset: int = 0
    limit: int = 20
