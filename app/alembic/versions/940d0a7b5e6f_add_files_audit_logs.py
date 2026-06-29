"""add files_audit_logs and files_audit_metadata tables

Revision ID: 940d0a7b5e6f
Revises: 840c0e6f2b3d
Create Date: 2026-05-25 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "940d0a7b5e6f"
down_revision: Union[str, Sequence[str], None] = "840c0e6f2b3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "files_audit_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("timestamp", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "action IN ('upload', 'download', 'delete', 'restore', 'permanent_delete')",
            name="chk_audit_action",
        ),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_files_audit_logs_file_id", "files_audit_logs", ["file_id"])
    op.create_index("idx_files_audit_logs_user_id", "files_audit_logs", ["user_id"])
    op.create_index("idx_files_audit_logs_timestamp", "files_audit_logs", ["timestamp"])
    op.create_index("idx_files_audit_logs_action", "files_audit_logs", ["action"])

    op.create_table(
        "files_audit_metadata",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("audit_log_id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(255), nullable=False),
        sa.Column("value", sa.TEXT(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["audit_log_id"], ["files_audit_logs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("audit_log_id", "key", name="uq_audit_log_metadata_key"),
    )
    op.create_index(
        "idx_files_audit_metadata_key", "files_audit_metadata", ["key"]
    )
    op.create_index(
        "idx_files_audit_metadata_audit_log_id",
        "files_audit_metadata",
        ["audit_log_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_files_audit_metadata_audit_log_id", table_name="files_audit_metadata"
    )
    op.drop_index("idx_files_audit_metadata_key", table_name="files_audit_metadata")
    op.drop_table("files_audit_metadata")
    op.drop_index("idx_files_audit_logs_action", table_name="files_audit_logs")
    op.drop_index("idx_files_audit_logs_timestamp", table_name="files_audit_logs")
    op.drop_index("idx_files_audit_logs_user_id", table_name="files_audit_logs")
    op.drop_index("idx_files_audit_logs_file_id", table_name="files_audit_logs")
    op.drop_table("files_audit_logs")
