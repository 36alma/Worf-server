"""post címkék (post_tag, post_tag_link)

Revision ID: a9b0c1d2e3f4
Revises: e8f3c3231ba5
Create Date: 2026-10-26 03:00:00.000000

Az egyediség (group_id, name_key); a NULL group_id (globális címke) is egyedinek számít
(NULLS NOT DISTINCT, PG15+).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a9b0c1d2e3f4"
down_revision: Union[str, Sequence[str], None] = "e8f3c3231ba5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "post_tag",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("name_key", sa.String(length=32), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "name_key", name="uq_post_tag_group_name", postgresql_nulls_not_distinct=True),
    )
    op.create_table(
        "post_tag_link",
        sa.Column("post_id", sa.UUID(), nullable=False),
        sa.Column("tag_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["post.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["post_tag.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "tag_id"),
    )
    op.create_index("ix_post_tag_link_tag_id", "post_tag_link", ["tag_id"])


def downgrade() -> None:
    op.drop_index("ix_post_tag_link_tag_id", table_name="post_tag_link")
    op.drop_table("post_tag_link")
    op.drop_table("post_tag")
