"""add storage_limit_bytes to users and groups

Revision ID: 840c0e6f2b3d
Revises: 830b0e5f1a2c
Create Date: 2026-05-24 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "840c0e6f2b3d"
down_revision: Union[str, Sequence[str], None] = "830b0e5f1a2c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("storage_limit_bytes", sa.BIGINT(), nullable=True))
    op.add_column("groups", sa.Column("storage_limit_bytes", sa.BIGINT(), nullable=True))


def downgrade() -> None:
    op.drop_column("groups", "storage_limit_bytes")
    op.drop_column("users", "storage_limit_bytes")
