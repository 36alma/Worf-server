"""extend files_audit_logs: new actions, FK CASCADE

Revision ID: a1b2c3d4e5f6
Revises: 940d0a7b5e6f
Create Date: 2026-05-28 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "940d0a7b5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE files_audit_logs "
        "DROP CONSTRAINT chk_audit_action"
    )
    op.execute(
        "ALTER TABLE files_audit_logs "
        "ADD CONSTRAINT chk_audit_action "
        "CHECK (action IN ('upload', 'download', 'delete', 'restore', "
        "'permanent_delete', 'modify', 'rename', 'share'))"
    )
    op.execute(
        "ALTER TABLE files_audit_logs "
        "DROP CONSTRAINT files_audit_logs_file_id_fkey, "
        "ADD CONSTRAINT files_audit_logs_file_id_fkey "
        "FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE files_audit_logs "
        "DROP CONSTRAINT chk_audit_action"
    )
    op.execute(
        "ALTER TABLE files_audit_logs "
        "ADD CONSTRAINT chk_audit_action "
        "CHECK (action IN ('upload', 'download', 'delete', 'restore', 'permanent_delete'))"
    )
    op.execute(
        "ALTER TABLE files_audit_logs "
        "DROP CONSTRAINT files_audit_logs_file_id_fkey, "
        "ADD CONSTRAINT files_audit_logs_file_id_fkey "
        "FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE SET NULL"
    )
