import datetime
from typing import Literal, Optional
import re

from pydantic import Field, field_validator
from schemas.IN.bearer import Bearer


class UploadStart(Bearer):
    filename: str
    mime_type: str
    scope: str
    group_id: Optional[str] = None
    folder_id: Optional[str] = None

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


class FileList(Bearer):
    scope: str = "private"
    group_id: Optional[str] = None
    folder_id: Optional[str] = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str):
        """Validate scope: must be 'private' or 'group'."""
        if v not in ('private', 'group'):
            raise ValueError('Scope must be "private" or "group"')
        return v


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


class FileShareWithUser(Bearer):
    file_id: str
    target_user_id: str
    can_view: bool = True
    can_download: bool = True
    can_edit: bool = False
    can_delete: bool = False
    can_share: bool = False
    expiration_date: Optional[str] = None


class FileShareUserRevoke(Bearer):
    file_id: str
    target_user_id: str


class FileShareUserList(Bearer):
    file_id: str


class FileShareWithGroup(Bearer):
    file_id: str
    group_id: str
    can_view: bool = True
    can_download: bool = True
    can_edit: bool = False
    can_delete: bool = False
    can_share: bool = False
    expiration_date: Optional[str] = None


class FileShareRevoke(Bearer):
    file_id: str
    group_id: str


class FileShareGroupList(Bearer):
    file_id: str


class FileShareTargets(Bearer):
    file_id: str


class FileRename(Bearer):
    file_id: str
    name: str

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str):
        if not v or len(v) > 255:
            raise ValueError('Name must be 1-255 characters')
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('Name contains invalid path characters')
        if not re.match(r'^[a-zA-Z0-9._\-\s()]+$', v):
            raise ValueError('Name contains invalid characters')
        return v.strip()


class FileMove(Bearer):
    file_id: str
    target_folder_id: Optional[str] = None


class FileCopy(Bearer):
    file_id: str
    target_folder_id: Optional[str] = None


class ShareLinkCreate(Bearer):
    file_id: str
    permission: str = "download"
    expires_at: Optional[str] = None
    password: Optional[str] = None

    @field_validator('permission')
    @classmethod
    def validate_permission(cls, v: str):
        if v not in ('view', 'download'):
            raise ValueError('permission must be "view" or "download"')
        return v

    @field_validator('password')
    @classmethod
    def validate_password(cls, v: Optional[str]):
        if v is not None and (len(v) < 1 or len(v) > 128):
            raise ValueError('password must be 1-128 characters')
        return v


class ShareLinkRevoke(Bearer):
    link_id: str


class ShareLinkList(Bearer):
    file_id: str


class FileStar(Bearer):
    file_id: str


class FileUnstar(Bearer):
    file_id: str


class StarredList(Bearer):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class SharedWithMeList(Bearer):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class SharedFilesList(Bearer):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    source: Optional[Literal["user", "group", "group_scope"]] = None
    group_id: Optional[str] = None
    shared_by_user_id: Optional[str] = None
    shared_from: Optional[datetime.datetime] = None
    shared_to: Optional[datetime.datetime] = None
    q: Optional[str] = Field(default=None, max_length=255)
    mime_type: Optional[str] = Field(default=None, max_length=255)
    sort: Literal["shared_at", "name", "size"] = "shared_at"
    order: Literal["asc", "desc"] = "desc"
    include_own: bool = True


class StorageUsageRequest(Bearer):
    scope: str = "private"
    group_id: Optional[str] = None

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str):
        """Validate scope: must be 'private' or 'group'."""
        if v not in ('private', 'group'):
            raise ValueError('Scope must be "private" or "group"')
        return v


class FileShareWithGroupBulk(Bearer):
    file_ids: list[str] = Field(min_length=1, max_length=100)
    group_id: str
    can_view: bool = True
    can_download: bool = True
    can_edit: bool = False
    can_delete: bool = False
    can_share: bool = False
    expiration_date: Optional[str] = None
