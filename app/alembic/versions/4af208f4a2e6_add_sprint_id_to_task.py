"""add sprint_id to task

Revision ID: 4af208f4a2e6
Revises: 04cd0c8f1a92
Create Date: 2026-08-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4af208f4a2e6"
down_revision: Union[str, Sequence[str], None] = "04cd0c8f1a92"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FK_NAME = "fk_task_sprint_id_task_sprint"
_IX_NAME = "ix_task_sprint_id"


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_columns = {c["name"] for c in inspector.get_columns("task")}
    existing_indexes = {i["name"] for i in inspector.get_indexes("task")}

    if "sprint_id" not in existing_columns:
        op.add_column("task", sa.Column("sprint_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            _FK_NAME, "task", "task_sprint", ["sprint_id"], ["id"], ondelete="SET NULL",
        )
    if _IX_NAME not in existing_indexes:
        op.create_index(_IX_NAME, "task", ["sprint_id"])


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_indexes = {i["name"] for i in inspector.get_indexes("task")}
    existing_fks = {fk["name"] for fk in inspector.get_foreign_keys("task")}
    existing_columns = {c["name"] for c in inspector.get_columns("task")}

    if _IX_NAME in existing_indexes:
        op.drop_index(_IX_NAME, table_name="task")
    if _FK_NAME in existing_fks:
        op.drop_constraint(_FK_NAME, "task", type_="foreignkey")
    if "sprint_id" in existing_columns:
        op.drop_column("task", "sprint_id")
