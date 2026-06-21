from typing import Optional
import re

from pydantic import field_validator
from schemas.IN.bearer import Bearer


class UploadStart(Bearer):
    filename: str
    mime_type: str
    scope: str
    group_id: Optional[str] = None

    @field_validator('filename')
    @classmethod
    def validate_filename(cls, v: str):
        """Validate filename: no path traversal, reasonable length, safe characters."""
        if not v or len(v) > 255:
            raise ValueError('Filename must be 1-255 characters')
        # Block path traversal attempts
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('Filename contains invalid path characters')
        # Only allow safe characters: alphanumeric, dash, underscore, dot, space
        if not re.match(r'^[a-zA-Z0-9._\-\s()]+$', v):
            raise ValueError('Filename contains invalid characters')
        return v.strip()

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str):
        """Validate scope: must be 'private' or 'group'."""
        if v not in ('private', 'group'):
            raise ValueError('Scope must be "private" or "group"')
        return v


class UploadComplete(Bearer):
    upload_id: str
    file_id: str
    original_name: str

    @field_validator('original_name')
    @classmethod
    def validate_original_name(cls, v: str):
        """Validate original_name for same safety constraints as filename."""
        if not v or len(v) > 255:
            raise ValueError('Original name must be 1-255 characters')
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('Original name contains invalid path characters')
        if not re.match(r'^[a-zA-Z0-9._\-\s()]+$', v):
            raise ValueError('Original name contains invalid characters')
        return v.strip()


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


class FileShare(Bearer):
    file_id: str
    group_id: Optional[str] = None


class FileShareWithGroup(Bearer):
    file_id: str
    group_id: str


class FileShareRevoke(Bearer):
    file_id: str
    group_id: str


class FileShareGroupList(Bearer):
    file_id: str
