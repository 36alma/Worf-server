"""add task_sprint table

Revision ID: 27edacde0bec
Revises: d7f3a9c1e2b4
Create Date: 2026-08-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "27edacde0bec"
down_revision: Union[str, Sequence[str], None] = "d7f3a9c1e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "task_sprint" not in inspector.get_table_names():
        op.create_table(
            "task_sprint",
            sa.Column("id", sa.UUID(), nullable=False),
            sa.Column("group_id", sa.UUID(), nullable=False),
            sa.Column("sprint_name", sa.String(length=255), nullable=False),
            sa.Column("sprint_goal", sa.Text(), nullable=True),
            sa.Column("start_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column("end_date", sa.DateTime(timezone=True), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now()),
            sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        )
        op.create_index("ix_task_sprint_group_id", "task_sprint", ["group_id"])


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "task_sprint" in inspector.get_table_names():
        index_names = {index["name"] for index in inspector.get_indexes("task_sprint")}
        if "ix_task_sprint_group_id" in index_names:
            op.drop_index("ix_task_sprint_group_id", table_name="task_sprint")
        op.drop_table("task_sprint")
