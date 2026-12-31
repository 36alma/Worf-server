from pydantic import BaseModel


class AuditMetadataEntry(BaseModel):
    key: str
    value: str | None


class FileAuditLogEntry(BaseModel):
    id: str
    file_id: str | None
    user_id: str
    action: str
    ip_address: str | None
    timestamp: str
    metadata: list[AuditMetadataEntry]


class FileAuditLogResponse(BaseModel):
    items: list[FileAuditLogEntry]
    total: int
    offset: int
    limit: int


class UploadStartResponse(BaseModel):
    upload_id: str
    presigned_post_url: str
    presigned_post_fields: dict[str, str]
    file_id: str
    folder_id: str | None
    expires_in: int


class UploadCompleteResponse(BaseModel):
    file_id: str
    original_name: str
    mime_type: str
    size_bytes: int


class SetStorageLimitResponse(BaseModel):
    target_id: str
    target_type: str
    limit_bytes: int | None


class DownloadRequestResponse(BaseModel):
    download_token: str
    expires_in: int


class FileMetadataResponse(BaseModel):
    file_id: str
    original_name: str
    mime_type: str | None
    size_bytes: int | None
    uploaded_at: str
    scope: str
    is_owner: bool
    can_share: bool
    folder_id: str | None = None
    thumbnail_status: str | None = None
    width: int | None = None
    height: int | None = None
    is_starred: bool = False


class FileListEntry(BaseModel):
    id: str
    original_name: str
    mime_type: str | None
    size_bytes: int | None
    scope: str
    uploaded_at: str
    is_owner: bool
    can_share: bool
    folder_id: str | None = None
    is_starred: bool = False


class FileListResponse(BaseModel):
    items: list[FileListEntry]
    total: int
    offset: int
    limit: int


class FileDeleteResponse(BaseModel):
    file_id: str
    message: str


class FileInTrashOut(BaseModel):
    id: str
    original_name: str
    mime_type: str | None
    size_bytes: int | None
    scope: str
    deleted_at: str | None
    uploaded_at: str | None


class TrashListResponse(BaseModel):
    items: list[FileInTrashOut]
    total: int
    offset: int
    limit: int


class FileRestoreResponse(BaseModel):
    id: str
    original_name: str
    deleted_at: None


class FilePermanentDeleteResponse(BaseModel):
    status: str
    file_id: str


class FileShareWithGroupResponse(BaseModel):
    file_id: str
    group_id: str
    group_name: str
    can_view: bool
    can_download: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_with_count: int
    shared_at: str
    expiration_date: str | None = None


class FileShareRevokeResponse(BaseModel):
    status: str
    file_id: str
    group_id: str


class FileGroupShareEntry(BaseModel):
    group_id: str
    group_name: str
    can_view: bool
    can_download: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None


class ShareTargetFlags(BaseModel):
    can_view: bool
    can_download: bool
    can_edit: bool
    can_delete: bool
    can_share: bool


class ShareTargetGroup(ShareTargetFlags):
    group_id: str
    group_name: str
    already_shared: bool = False


class ShareTargetUserGroup(ShareTargetFlags):
    group_id: str
    group_name: str


class ShareTargetUser(ShareTargetFlags):
    user_id: str
    username: str
    full_name: str | None = None
    already_shared: bool = False
    groups: list[ShareTargetUserGroup]


class FileShareGroupTargetsResponse(BaseModel):
    file_id: str
    groups: list[ShareTargetGroup]


class FileShareUserTargetsResponse(BaseModel):
    file_id: str
    users: list[ShareTargetUser]


class FileShareGroupListResponse(BaseModel):
    file_id: str
    groups: list[FileGroupShareEntry]


class FileShareWithUserResponse(BaseModel):
    file_id: str
    target_user_id: str
    can_view: bool
    can_download: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None = None


class FileShareUserRevokeResponse(BaseModel):
    status: str
    file_id: str
    target_user_id: str


class FileUserShareEntry(BaseModel):
    user_id: str
    can_view: bool
    can_download: bool
    can_edit: bool
    can_delete: bool
    can_share: bool
    shared_at: str
    expiration_date: str | None


class FileShareUserListResponse(BaseModel):
    file_id: str
    users: list[FileUserShareEntry]


class FileRenameResponse(BaseModel):
    file_id: str
    original_name: str


class FileMoveResponse(BaseModel):
    file_id: str
    folder_id: str | None


class FileCopyResponse(BaseModel):
    file_id: str
    original_name: str
    size_bytes: int | None
    folder_id: str | None


class ShareLinkCreateResponse(BaseModel):
    link_id: str
    token: str
    permission: str
    expires_at: str | None
    has_password: bool


class ShareLinkEntry(BaseModel):
    link_id: str
    permission: str
    has_password: bool
    expires_at: str | None
    created_at: str
    access_count: int
    last_accessed_at: str | None


class ShareLinkListResponse(BaseModel):
    file_id: str
    links: list[ShareLinkEntry]


class ShareLinkRevokeResponse(BaseModel):
    status: str
    link_id: str


class StarResponse(BaseModel):
    status: str
    file_id: str
    is_starred: bool


class StorageUsageResponse(BaseModel):
    scope: str
    target_id: str | None
    used_bytes: int
    limit_bytes: int | None


class FileShareGroupBulkFailure(BaseModel):
    file_id: str
    reason: str


class FileShareGroupBulkResponse(BaseModel):
    group_id: str
    succeeded: list[str]
    failed: list[FileShareGroupBulkFailure]


class SharedFileSharer(BaseModel):
    user_id: str
    username: str


class SharedFileSource(ShareTargetFlags):
    type: str
    group_id: str | None = None
    group_name: str | None = None
    shared_by: SharedFileSharer
    shared_at: str | None = None
    expiration_date: str | None = None


class SharedFileEntry(BaseModel):
    id: str
    original_name: str
    mime_type: str
    size_bytes: int | None = None
    uploaded_at: str
    folder_id: str | None = None
    is_owner: bool = False
    can_share: bool
    owner: SharedFileSharer
    latest_shared_at: str
    sources: list[SharedFileSource]


class SharedFilesGroupFacet(BaseModel):
    group_id: str
    group_name: str
    file_count: int


class SharedFilesSharerFacet(BaseModel):
    user_id: str
    username: str
    file_count: int


class SharedFilesSourceFacet(BaseModel):
    source: str
    file_count: int


class SharedFilesFacets(BaseModel):
    groups: list[SharedFilesGroupFacet]
    shared_by: list[SharedFilesSharerFacet]
    sources: list[SharedFilesSourceFacet]


class SharedFilesListResponse(BaseModel):
    files: list[SharedFileEntry]
    total: int
    offset: int
    limit: int
    facets: SharedFilesFacets
