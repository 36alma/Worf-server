from typing import Optional

from pydantic import Field, field_validator
from schemas.IN.bearer import Bearer
from schemas.IN.safe_name import validate_safe_name


class FolderCreate(Bearer):
    name: str
    scope: str = "private"
    group_id: Optional[str] = None
    parent_folder_id: Optional[str] = None

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str):
        return validate_safe_name(v, 'Name')

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str):
        if v not in ('private', 'group'):
            raise ValueError('Scope must be "private" or "group"')
        return v


class FolderRename(Bearer):
    folder_id: str
    name: str

    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str):
        return validate_safe_name(v, 'Name')


class FolderMove(Bearer):
    folder_id: str
    new_parent_folder_id: Optional[str] = None


class FolderCopy(Bearer):
    folder_id: str
    target_folder_id: Optional[str] = None


class FolderMetadataRequest(Bearer):
    folder_id: str


class FolderList(Bearer):
    folder_id: Optional[str] = None
    scope: str = "private"
    group_id: Optional[str] = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str):
        if v not in ('private', 'group'):
            raise ValueError('Scope must be "private" or "group"')
        return v


class FolderDelete(Bearer):
    folder_id: str


class FolderRestoreRequest(Bearer):
    folder_id: str


class FolderPermanentDeleteRequest(Bearer):
    folder_id: str


class FolderAuditLogRequest(Bearer):
    folder_id: str
    offset: int = 0
    limit: int = 20


class FolderShareWithUser(Bearer):
    folder_id: str
    target_user_id: str
    can_view: bool = True
    can_download: bool = True
    can_upload: bool = False
    can_edit: bool = False
    can_delete: bool = False
    can_share: bool = False
    expiration_date: Optional[str] = None


class FolderShareUserRevoke(Bearer):
    folder_id: str
    target_user_id: str


class FolderShareUserList(Bearer):
    folder_id: str


class FolderShareWithGroup(Bearer):
    folder_id: str
    group_id: str
    can_view: bool = True
    can_download: bool = True
    can_upload: bool = False
    can_edit: bool = False
    can_delete: bool = False
    can_share: bool = False
    expiration_date: Optional[str] = None


class FolderShareGroupRevoke(Bearer):
    folder_id: str
    group_id: str


class FolderShareGroupList(Bearer):
    folder_id: str


class FolderShareTargets(Bearer):
    folder_id: str


class FolderStar(Bearer):
    folder_id: str


class FolderUnstar(Bearer):
    folder_id: str
