"""post lejárat (expires_at)

Revision ID: c1d2e3f4a5b6
Revises: b0c1d2e3f4a5
Create Date: 2026-10-26 05:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, Sequence[str], None] = "b0c1d2e3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_post_status_expires_at", "post", ["status", "expires_at"])


def downgrade() -> None:
    op.drop_index("ix_post_status_expires_at", table_name="post")
    op.drop_column("post", "expires_at")
