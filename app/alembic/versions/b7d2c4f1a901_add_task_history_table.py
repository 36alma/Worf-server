"""add task_history table

Revision ID: b7d2c4f1a901
Revises: e3f4a9c1d2b7
Create Date: 2026-04-18 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "b7d2c4f1a901"
down_revision: Union[str, Sequence[str], None] = "e3f4a9c1d2b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


task_history_action_type = sa.Enum(
    "CREATED",
    "STATUS_CHANGED",
    "ASSIGNEE_CHANGED",
    "REPORTER_CHANGED",
    "SUMMARY_CHANGED",
    "DESCRIPTION_CHANGED",
    "TYPE_CHANGED",
    "PRIORITY_CHANGED",
    "STORY_POINTS_CHANGED",
    "DUE_AT_CHANGED",
    "STARTED_AT_CHANGED",
    "COMPLETED_AT_CHANGED",
    "ARCHIVE_CHANGED",
    name="task_history_action_type",
)

task_history_action_type_column = postgresql.ENUM(
    "CREATED",
    "STATUS_CHANGED",
    "ASSIGNEE_CHANGED",
    "REPORTER_CHANGED",
    "SUMMARY_CHANGED",
    "DESCRIPTION_CHANGED",
    "TYPE_CHANGED",
    "PRIORITY_CHANGED",
    "STORY_POINTS_CHANGED",
    "DUE_AT_CHANGED",
    "STARTED_AT_CHANGED",
    "COMPLETED_AT_CHANGED",
    "ARCHIVE_CHANGED",
    name="task_history_action_type",
    create_type=False,
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing_tables = set(inspector.get_table_names())
    existing_indexes = {index["name"] for index in inspector.get_indexes(
        "task_history")} if "task_history" in existing_tables else set()

    task_history_action_type.create(bind, checkfirst=True)

    if "task_history" not in existing_tables:
        op.create_table(
            "task_history",
            sa.Column("id", sa.UUID(), nullable=False),
            sa.Column("task_id", sa.UUID(), nullable=False),
            sa.Column("group_id", sa.UUID(), nullable=False),
            sa.Column("user_id", sa.UUID(), nullable=True),
            sa.Column("action_type", task_history_action_type_column, nullable=False),
            sa.Column("old_value", sa.Text(), nullable=True),
            sa.Column("new_value", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(
                    timezone=True),
                nullable=False,
                server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        existing_indexes = set()

    if "ix_task_history_task_id" not in existing_indexes:
        op.create_index("ix_task_history_task_id", "task_history", ["task_id"], unique=False)
    if "ix_task_history_group_id" not in existing_indexes:
        op.create_index("ix_task_history_group_id", "task_history", ["group_id"], unique=False)
    if "ix_task_history_user_id" not in existing_indexes:
        op.create_index("ix_task_history_user_id", "task_history", ["user_id"], unique=False)
    if "ix_task_history_action_type" not in existing_indexes:
        op.create_index(
            "ix_task_history_action_type",
            "task_history",
            ["action_type"],
            unique=False)
    if "ix_task_history_created_at" not in existing_indexes:
        op.create_index("ix_task_history_created_at", "task_history", ["created_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing_tables = set(inspector.get_table_names())
    if "task_history" in existing_tables:
        existing_indexes = {index["name"] for index in inspector.get_indexes("task_history")}
        if "ix_task_history_created_at" in existing_indexes:
            op.drop_index("ix_task_history_created_at", table_name="task_history")
        if "ix_task_history_action_type" in existing_indexes:
            op.drop_index("ix_task_history_action_type", table_name="task_history")
        if "ix_task_history_user_id" in existing_indexes:
            op.drop_index("ix_task_history_user_id", table_name="task_history")
        if "ix_task_history_group_id" in existing_indexes:
            op.drop_index("ix_task_history_group_id", table_name="task_history")
        if "ix_task_history_task_id" in existing_indexes:
            op.drop_index("ix_task_history_task_id", table_name="task_history")
        op.drop_table("task_history")

    task_history_action_type.drop(bind, checkfirst=True)
