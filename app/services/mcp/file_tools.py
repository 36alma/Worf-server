from typing import Any

from schemas.IN.files import FileDelete, FileList, FileMetadata
from services.files.share_service import FileShareService
from services.files.upload_service import FileUploadService
from services.mcp.access_control import ensure_scope
from services.mcp.auth import require_mcp_identity

_upload_service = FileUploadService()
_share_service = FileShareService()

# A file_id/group_id mezők a szolgáltatás rétegben maguk validálódnak (kódolt
# azonosító dekódolás), ezért itt nincs külön dekódolás - lásd
# FileUploadService/FileShareService docstringjeit.
_MCP_PLACEHOLDER_BEARER = "mcp-internal"


def list_files_impl(
    scope: str = "private",
    group_id: str | None = None,
    folder_id: str | None = None,
    offset: int = 0,
    limit: int = 20,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.read")
    rows, total = _upload_service.list_files(
        bearer=None,
        body=FileList(
            Bearer=_MCP_PLACEHOLDER_BEARER, scope=scope, group_id=group_id,
            folder_id=folder_id, offset=offset, limit=limit,
        ),
        ip=identity.ip,
        user_id=identity.user_id,
    )
    return {"files": rows, "total": total}


def get_file_metadata_impl(file_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.read")
    return _upload_service.get_file_metadata(
        bearer=None,
        body=FileMetadata(Bearer=_MCP_PLACEHOLDER_BEARER, file_id=file_id),
        ip=identity.ip,
        user_id=identity.user_id,
    )


def delete_file_impl(file_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.write")
    return _upload_service.delete_file(
        bearer=None,
        body=FileDelete(Bearer=_MCP_PLACEHOLDER_BEARER, file_id=file_id),
        ip=identity.ip,
        user_id=identity.user_id,
    )


def share_file_with_group_impl(
    file_id: str,
    group_id: str,
    can_view: bool = True,
    can_download: bool = True,
    can_edit: bool = False,
    can_delete: bool = False,
    can_share: bool = False,
    expiration_date: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.share")
    return _share_service.share_with_group(
        bearer=None, file_id_encoded=file_id, group_id_raw=group_id, ip=identity.ip,
        can_view=can_view, can_download=can_download, can_edit=can_edit,
        can_delete=can_delete, can_share=can_share, expiration_date=expiration_date,
        user_id=identity.user_id,
    )


def revoke_group_share_impl(file_id: str, group_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.share")
    return _share_service.revoke_group_share(
        bearer=None, file_id_encoded=file_id, group_id_raw=group_id, ip=identity.ip,
        user_id=identity.user_id,
    )


def list_group_shares_impl(file_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.read")
    return _share_service.list_group_shares(
        bearer=None, file_id_encoded=file_id, ip=identity.ip, user_id=identity.user_id,
    )


def share_file_with_user_impl(
    file_id: str,
    user_id: str,
    can_view: bool = True,
    can_download: bool = True,
    can_edit: bool = False,
    can_delete: bool = False,
    can_share: bool = False,
    expiration_date: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.share")
    return _share_service.share_with_user(
        bearer=None, file_id_encoded=file_id, target_user_id_raw=user_id, ip=identity.ip,
        can_view=can_view, can_download=can_download, can_edit=can_edit,
        can_delete=can_delete, can_share=can_share, expiration_date=expiration_date,
        user_id=identity.user_id,
    )


def revoke_user_share_impl(file_id: str, user_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.share")
    return _share_service.revoke_user_share(
        bearer=None, file_id_encoded=file_id, target_user_id_raw=user_id, ip=identity.ip,
        user_id=identity.user_id,
    )


def list_user_shares_impl(file_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    ensure_scope(identity, "files.read")
    return _share_service.list_user_shares(
        bearer=None, file_id_encoded=file_id, ip=identity.ip, user_id=identity.user_id,
    )
