"""post időzített publikálás (scheduled állapot, publish_at)

Revision ID: b0c1d2e3f4a5
Revises: a9b0c1d2e3f4
Create Date: 2026-10-26 04:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b0c1d2e3f4a5"
down_revision: Union[str, Sequence[str], None] = "a9b0c1d2e3f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("post", sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("ck_post_status", "post", type_="check")
    op.create_check_constraint(
        "ck_post_status", "post", "status IN ('draft', 'scheduled', 'published', 'archived')")
    op.create_index("ix_post_status_publish_at", "post", ["status", "publish_at"])


def downgrade() -> None:
    op.drop_index("ix_post_status_publish_at", table_name="post")
    op.execute("UPDATE post SET status = 'draft' WHERE status = 'scheduled'")
    op.drop_constraint("ck_post_status", "post", type_="check")
    op.create_check_constraint("ck_post_status", "post", "status IN ('draft', 'published', 'archived')")
    op.drop_column("post", "publish_at")
