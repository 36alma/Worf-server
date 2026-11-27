"""post jóváhagyási folyamat (pending_review, post_review, groups.require_post_review)

Revision ID: 680b1267cfc9
Revises: a5b6c7d8e9f0
Create Date: 2026-10-26 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "680b1267cfc9"
down_revision: Union[str, Sequence[str], None] = "a5b6c7d8e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_post_status", "post", type_="check")
    op.create_check_constraint(
        "ck_post_status", "post", "status IN ('draft', 'pending_review', 'scheduled', 'published', 'archived')")
    op.add_column("groups", sa.Column("require_post_review", sa.Boolean(), nullable=False, server_default="false"))
    op.create_table(
        "post_review",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=False),
        sa.Column("requested_by", sa.UUID(), nullable=True),
        sa.Column("reviewer_id", sa.UUID(), nullable=True),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["post_id"], ["post.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("decision IN ('pending', 'approved', 'rejected', 'withdrawn')", name="ck_post_review_decision"),
    )
    op.create_index("ix_post_review_post_id", "post_review", ["post_id"])
    op.create_index(
        "uq_post_review_one_pending", "post_review", ["post_id"], unique=True,
        postgresql_where=sa.text("decision = 'pending'"))


def downgrade() -> None:
    op.drop_index("uq_post_review_one_pending", table_name="post_review")
    op.drop_index("ix_post_review_post_id", table_name="post_review")
    op.drop_table("post_review")
    op.drop_column("groups", "require_post_review")
    op.execute("UPDATE post SET status = 'draft' WHERE status = 'pending_review'")
    op.drop_constraint("ck_post_status", "post", type_="check")
    op.create_check_constraint(
        "ck_post_status", "post", "status IN ('draft', 'scheduled', 'published', 'archived')")
