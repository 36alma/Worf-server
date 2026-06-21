"""add file_group_shares table + fix files_shares constraints

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-06-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create files_group_shares table
    op.create_table(
        "files_group_shares",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("shared_by_user_id", sa.UUID(), nullable=False),
        sa.Column("view_permission", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("edit_permission", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("shared_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("expiration_date", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_id", "group_id", name="uq_file_group_share"),
    )
    op.create_index("idx_file_group_shares_group", "files_group_shares", ["group_id"])

    # Fix files_shares: drop old unique constraints, add composite unique
    op.drop_constraint("files_shares_file_id_key", "files_shares", type_="unique")
    op.drop_constraint("files_shares_shared_with_user_id_key", "files_shares", type_="unique")
    op.create_unique_constraint(
        "uq_file_user_share", "files_shares", [
            "file_id", "shared_with_user_id"])

    # Extend audit action check constraint to include new actions
    op.execute(
        "ALTER TABLE files_audit_logs "
        "DROP CONSTRAINT chk_audit_action"
    )
    op.execute(
        "ALTER TABLE files_audit_logs "
        "ADD CONSTRAINT chk_audit_action "
        "CHECK (action IN ('upload', 'download', 'delete', 'restore', "
        "'permanent_delete', 'modify', 'rename', 'share', "
        "'share_group', 'revoke_share_group'))"
    )


def downgrade() -> None:
    # Restore audit action check constraint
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

    # Revert files_shares constraints
    op.drop_constraint("uq_file_user_share", "files_shares", type_="unique")
    op.create_unique_constraint("files_shares_file_id_key", "files_shares", ["file_id"])
    op.create_unique_constraint(
        "files_shares_shared_with_user_id_key",
        "files_shares",
        ["shared_with_user_id"])

    # Drop files_group_shares table
    op.drop_index("idx_file_group_shares_group", table_name="files_group_shares")
    op.drop_table("files_group_shares")
