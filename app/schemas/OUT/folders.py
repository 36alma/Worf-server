from pydantic import BaseModel

from schemas.OUT.files import (
    AuditMetadataEntry, FileListEntry, ShareTargetFlags, ShareTargetGroup, ShareTargetUserGroup,
)


class FolderCreateResponse(BaseModel):
    folder_id: str
    name: str
    scope: str
    parent_folder_id: str | None
    created_at: str


class FolderRenameResponse(BaseModel):
    folder_id: str
    name: str


class FolderMoveResponse(BaseModel):
    folder_id: str
    parent_folder_id: str | None


class FolderCopyResponse(BaseModel):
    folder_id: str
    name: str
    parent_folder_id: str | None
    folder_count: int
    file_count: int
    size_bytes: int


class FolderMetadataResponse(BaseModel):
    folder_id: str
    name: str
    scope: str
    is_owner: bool
    can_share: bool
    parent_folder_id: str | None
    created_at: str
    is_starred: bool = False


class FolderListEntry(BaseModel):
    id: str
    name: str
    scope: str
    created_at: str
    is_owner: bool
    can_share: bool
    is_starred: bool = False


class FolderListResponse(BaseModel):
    folder_id: str | None
    subfolders: list[FolderListEntry]
    files: list[FileListEntry]
    subfolder_total: int
    file_total: int
    offset: int
    limit: int


class FolderDeleteResponse(BaseModel):
    folder_id: str
    message: str


class FolderInTrashOut(BaseModel):
    id: str
    name: str
    scope: str
    deleted_at: str | None
    created_at: str | None


class FolderTrashListResponse(BaseModel):
    items: list[FolderInTrashOut]
    total: int
    offset: int
    limit: int


class FolderRestoreResponse(BaseModel):
    id: str
    name: str
    deleted_at: None


class FolderPermanentDeleteResponse(BaseModel):
    status: str
    folder_id: str


class FolderAuditLogEntry(BaseModel):
    id: str
    folder_id: str | None
    user_id: str
    action: str
    ip_address: str | None
    timestamp: str
    metadata: list[AuditMetadataEntry]


class FolderAuditLogResponse(BaseModel):
    items: list[FolderAuditLogEntry]
    total: int
    offset: int
    limit: int


class FolderShareWithUserResponse(BaseModel):
    folder_id: str
    target_user_id: str
    can_view: bool
    can_download: bool
    can_upload: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None = None


class FolderShareUserRevokeResponse(BaseModel):
    status: str
    folder_id: str
    target_user_id: str


class FolderUserShareEntry(BaseModel):
    user_id: str
    can_view: bool
    can_download: bool
    can_upload: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None


class FolderShareUserListResponse(BaseModel):
    folder_id: str
    users: list[FolderUserShareEntry]


class FolderShareWithGroupResponse(BaseModel):
    folder_id: str
    group_id: str
    group_name: str
    can_view: bool
    can_download: bool
    can_upload: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_with_count: int
    shared_at: str
    expiration_date: str | None = None


class FolderShareGroupRevokeResponse(BaseModel):
    status: str
    folder_id: str
    group_id: str


class FolderGroupShareEntry(BaseModel):
    group_id: str
    group_name: str
    can_view: bool
    can_download: bool
    can_upload: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None


class FolderShareGroupListResponse(BaseModel):
    folder_id: str
    groups: list[FolderGroupShareEntry]


class FolderStarResponse(BaseModel):
    status: str
    folder_id: str
    is_starred: bool


class StarredListResponse(BaseModel):
    files: list[FileListEntry]
    folders: list[FolderListEntry]
    file_total: int
    folder_total: int
    offset: int
    limit: int


class SharedWithMeListResponse(BaseModel):
    files: list[FileListEntry]
    folders: list[FolderListEntry]
    file_total: int
    folder_total: int
    offset: int
    limit: int


class FolderShareTargetGroup(ShareTargetGroup):
    can_upload: bool


class FolderShareTargetUserGroup(ShareTargetUserGroup):
    can_upload: bool


class FolderShareTargetUser(ShareTargetFlags):
    user_id: str
    username: str
    full_name: str | None = None
    already_shared: bool = False
    can_upload: bool
    groups: list[FolderShareTargetUserGroup]


class FolderShareGroupTargetsResponse(BaseModel):
    folder_id: str
    groups: list[FolderShareTargetGroup]


class FolderShareUserTargetsResponse(BaseModel):
    folder_id: str
    users: list[FolderShareTargetUser]
