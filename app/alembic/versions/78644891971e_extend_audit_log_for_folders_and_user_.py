"""extend files_audit_logs for folders and per-user file share actions

Revision ID: 78644891971e
Revises: 91f762d8cb4b
Create Date: 2026-08-30 10:20:00.000000

Az audit naplót (`files_audit_logs`) bővítjük egy opcionális `folder_id`
oszloppal ahelyett, hogy külön `folder_audit_logs` táblát vezetnénk be -
egységes idővonal, nincs duplikált lekérdezési/service kód. A
`chk_audit_action` CHECK-et a mappaműveletekkel és a most bekötött egyéni
fájlmegosztás akcióival egészítjük ki.

Megjegyzés: a `files_audit_logs.py` modellben lévő `chk_audit_action`
szöveg már a `b2c3d4e5f6a7` migráció óta elavult volt (hiányzott belőle a
`share_group`/`revoke_share_group`) - ez a migráció ezt is helyre teszi.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "78644891971e"
down_revision: Union[str, Sequence[str], None] = "91f762d8cb4b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FULL_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group'"
)

_PRE_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'share', 'share_group', 'revoke_share_group'"
)


def upgrade() -> None:
    op.add_column("files_audit_logs", sa.Column("folder_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "files_audit_logs_folder_id_fkey", "files_audit_logs", "folders",
        ["folder_id"], ["id"], ondelete="CASCADE")
    op.create_index("idx_files_audit_logs_folder_id", "files_audit_logs", ["folder_id"])

    op.create_check_constraint(
        "chk_audit_log_target", "files_audit_logs",
        "file_id IS NOT NULL OR folder_id IS NOT NULL")

    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_FULL_ACTION_LIST})")


def downgrade() -> None:
    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_PRE_ACTION_LIST})")

    op.drop_constraint("chk_audit_log_target", "files_audit_logs", type_="check")

    op.drop_index("idx_files_audit_logs_folder_id", table_name="files_audit_logs")
    op.drop_constraint("files_audit_logs_folder_id_fkey", "files_audit_logs", type_="foreignkey")
    op.drop_column("files_audit_logs", "folder_id")
