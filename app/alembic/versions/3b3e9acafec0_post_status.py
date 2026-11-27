"""post status (draft / published / archived)

Revision ID: 3b3e9acafec0
Revises: c5d6e7f8a9b0
Create Date: 2026-10-26 00:00:00.000000

A meglévő bejegyzések `published` állapotot kapnak, így továbbra is láthatók maradnak.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3b3e9acafec0"
down_revision: Union[str, Sequence[str], None] = "c5d6e7f8a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post", sa.Column("status", sa.String(length=16), nullable=False, server_default="published"))
    op.create_check_constraint("ck_post_status", "post", "status IN ('draft', 'published', 'archived')")
    op.create_index("ix_post_status", "post", ["status"])


def downgrade() -> None:
    op.drop_index("ix_post_status", table_name="post")
    op.drop_constraint("ck_post_status", "post", type_="check")
    op.drop_column("post", "status")
