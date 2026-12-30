"""add folder_copy audit action

Revision ID: f3a8b5c02d46
Revises: e2f7a4b91c35
Create Date: 2026-12-30 12:00:00.000000

A mappamásolás (`POST /v1/folders/copy`) naplózásához bővíti a
`chk_audit_action` CHECK-et.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f3a8b5c02d46"
down_revision: Union[str, Sequence[str], None] = "e2f7a4b91c35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FULL_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'move', 'copy', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'star', 'unstar', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group', 'folder_star', 'folder_unstar', 'folder_copy', "
    "'share_link_create', 'share_link_revoke', 'share_link_access'"
)

_PRE_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'move', 'copy', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'star', 'unstar', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group', 'folder_star', 'folder_unstar', "
    "'share_link_create', 'share_link_revoke', 'share_link_access'"
)


def upgrade() -> None:
    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_FULL_ACTION_LIST})")


def downgrade() -> None:
    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_PRE_ACTION_LIST})")
