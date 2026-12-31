"""thumbnail újrapróbálás oszlopai

Revision ID: b3d5f7a9c1e4
Revises: a9c4e7f1b2d8
Create Date: 2026-12-31

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b3d5f7a9c1e4"
down_revision: Union[str, None] = "a9c4e7f1b2d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("files", sa.Column("thumbnail_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("files", sa.Column("thumbnail_attempted_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("files", "thumbnail_attempted_at")
    op.drop_column("files", "thumbnail_attempts")
