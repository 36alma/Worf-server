"""email change revert links

Revision ID: e2b5f8a1c4d7
Revises: d4a7c1e9f2b6
Create Date: 2027-01-01

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2b5f8a1c4d7"
down_revision: Union[str, None] = "d4a7c1e9f2b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_change_reverts",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("old_email", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_email_change_reverts_user_id", "email_change_reverts", ["user_id"])
    op.create_index("ix_email_change_reverts_old_email", "email_change_reverts", ["old_email"])


def downgrade() -> None:
    op.drop_table("email_change_reverts")
