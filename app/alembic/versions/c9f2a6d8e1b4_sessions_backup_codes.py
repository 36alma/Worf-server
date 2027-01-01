"""per-device sessions and 2FA backup codes

Revision ID: c9f2a6d8e1b4
Revises: b7e1c4a9d2f3
Create Date: 2027-01-01
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9f2a6d8e1b4"
down_revision: Union[str, Sequence[str], None] = "b7e1c4a9d2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("label", sa.String(100), nullable=True))
    op.add_column("oauth_refresh_tokens", sa.Column("session_ended_at", sa.DateTime(timezone=True), nullable=True))
    for table in ("oauth_access_tokens", "push_tokens"):
        op.add_column(table, sa.Column("device_id", sa.UUID(), nullable=True))
        op.create_foreign_key(f"fk_{table}_device_id", table, "devices", ["device_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_oauth_access_tokens_device_id", "oauth_access_tokens", ["device_id"])
    op.create_table(
        "totp_backup_codes",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("selector", sa.String(4), nullable=False),
        sa.Column("code_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "selector", name="uq_totp_backup_codes_user_selector"),
    )


def downgrade() -> None:
    op.drop_table("totp_backup_codes")
    op.drop_index("ix_oauth_access_tokens_device_id", table_name="oauth_access_tokens")
    for table in ("oauth_access_tokens", "push_tokens"):
        op.drop_constraint(f"fk_{table}_device_id", table, type_="foreignkey")
        op.drop_column(table, "device_id")
    op.drop_column("oauth_refresh_tokens", "session_ended_at")
    op.drop_column("devices", "label")
