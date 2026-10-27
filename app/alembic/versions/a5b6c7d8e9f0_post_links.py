"""post kapcsolt entitások (post_link)

Revision ID: a5b6c7d8e9f0
Revises: f4a5b6c7d8e9
Create Date: 2026-10-26 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a5b6c7d8e9f0"
down_revision: Union[str, Sequence[str], None] = "f4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "post_link",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=16), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["post.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("post_id", "entity_type", "entity_id", name="uq_post_link"),
        sa.CheckConstraint("entity_type IN ('task', 'sprint', 'minutes', 'file')", name="ck_post_link_entity_type"),
    )
    op.create_index("ix_post_link_post_id", "post_link", ["post_id"])
    op.create_index("ix_post_link_entity_id", "post_link", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_post_link_entity_id", table_name="post_link")
    op.drop_index("ix_post_link_post_id", table_name="post_link")
    op.drop_table("post_link")
