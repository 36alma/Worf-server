"""post kitűzés (is_pinned, pinned_at)

Revision ID: 2b47de94e6c4
Revises: 3b3e9acafec0
Create Date: 2026-10-26 01:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2b47de94e6c4"
down_revision: Union[str, Sequence[str], None] = "3b3e9acafec0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post", sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("post", sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_post_is_pinned_pinned_at", "post", ["is_pinned", "pinned_at"])


def downgrade() -> None:
    op.drop_index("ix_post_is_pinned_pinned_at", table_name="post")
    op.drop_column("post", "pinned_at")
    op.drop_column("post", "is_pinned")
