"""add status and closed_at to task_sprint

Revision ID: a4f5b6c7d8e9
Revises: c4d5e6f7a8b9
Create Date: 2026-09-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a4f5b6c7d8e9"
down_revision: Union[str, Sequence[str], None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


sprint_status_enum = sa.Enum("PLANNED", "ACTIVE", "CLOSED", name="sprint_status")
sprint_status_column = postgresql.ENUM(
    "PLANNED", "ACTIVE", "CLOSED", name="sprint_status", create_type=False)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    sprint_status_enum.create(bind, checkfirst=True)

    existing_columns = {c["name"] for c in inspector.get_columns("task_sprint")}
    existing_indexes = {index["name"] for index in inspector.get_indexes("task_sprint")}

    if "status" not in existing_columns:
        op.add_column(
            "task_sprint",
            sa.Column(
                "status",
                sprint_status_column,
                nullable=False,
                server_default="PLANNED",
            ),
        )
    if "closed_at" not in existing_columns:
        op.add_column(
            "task_sprint",
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "ix_task_sprint_status" not in existing_indexes:
        op.create_index("ix_task_sprint_status", "task_sprint", ["status"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing_columns = {c["name"] for c in inspector.get_columns("task_sprint")}
    existing_indexes = {index["name"] for index in inspector.get_indexes("task_sprint")}

    if "ix_task_sprint_status" in existing_indexes:
        op.drop_index("ix_task_sprint_status", table_name="task_sprint")
    if "closed_at" in existing_columns:
        op.drop_column("task_sprint", "closed_at")
    if "status" in existing_columns:
        op.drop_column("task_sprint", "status")

    sprint_status_enum.drop(bind, checkfirst=True)
