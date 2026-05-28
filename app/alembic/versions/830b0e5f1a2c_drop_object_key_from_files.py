"""drop object_key column from files table

Revision ID: 830b0e5f1a2c
Revises: 8289d4fddb24
Create Date: 2026-05-24 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "830b0e5f1a2c"
down_revision: Union[str, Sequence[str], None] = "8289d4fddb24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("files_object_key_key", "files", type_="unique")
    op.drop_column("files", "object_key")


def downgrade() -> None:
    op.add_column(
        "files",
        sa.Column("object_key", sa.TEXT(), nullable=False),
    )
    op.create_unique_constraint("files_object_key_key", "files", ["object_key"])
