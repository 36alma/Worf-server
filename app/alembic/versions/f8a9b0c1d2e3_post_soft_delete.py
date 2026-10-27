"""post soft delete (deleted_at, deleted_by)

Revision ID: f8a9b0c1d2e3
Revises: e7f8a9b0c1d2
Create Date: 2026-10-26 02:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f8a9b0c1d2e3"
down_revision: Union[str, Sequence[str], None] = "e7f8a9b0c1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("post", sa.Column("deleted_by", sa.UUID(), nullable=True))
    op.create_foreign_key("fk_post_deleted_by_users", "post", "users", ["deleted_by"], ["id"], ondelete="SET NULL")
    op.create_index("ix_post_deleted_at", "post", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_post_deleted_at", table_name="post")
    op.drop_constraint("fk_post_deleted_by_users", "post", type_="foreignkey")
    op.drop_column("post", "deleted_by")
    op.drop_column("post", "deleted_at")
