"""allow targetless audit row for permanent folder delete

Revision ID: b7d1e94a3c58
Revises: e2f7a4b91c35
Create Date: 2026-12-30 21:00:00.000000

A végleges mappatörlés naplósora nem hivatkozhat a törölt mappára, ezért
`file_id` és `folder_id` is üres: ezt a `chk_audit_log_target` eddig tiltotta,
és a törlés a commit után hibával tért vissza.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "b7d1e94a3c58"
down_revision: Union[str, Sequence[str], None] = "e2f7a4b91c35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("chk_audit_log_target", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_log_target", "files_audit_logs",
        "file_id IS NOT NULL OR folder_id IS NOT NULL OR action = 'folder_permanent_delete'")


def downgrade() -> None:
    op.drop_constraint("chk_audit_log_target", "files_audit_logs", type_="check")
    # NOT VALID: a már meglévő törlési naplósorok megmaradnak, a szabály csak az újakra él
    op.create_check_constraint(
        "chk_audit_log_target", "files_audit_logs",
        "file_id IS NOT NULL OR folder_id IS NOT NULL", postgresql_not_valid=True)
