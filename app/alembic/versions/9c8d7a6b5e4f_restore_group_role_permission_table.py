"""restore group_role_permission table

Revision ID: 9c8d7a6b5e4f
Revises: 21c5432baff4
Create Date: 2026-03-28 15:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c8d7a6b5e4f"
down_revision: Union[str, Sequence[str], None] = "21c5432baff4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("group_role_permission"):
        op.create_table(
            "group_role_permission",
            sa.Column("id", sa.UUID(), nullable=False),
            sa.Column("group_role_id", sa.UUID(), nullable=False),
            sa.Column("group_permission_id", sa.UUID(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(
                    timezone=True),
                nullable=False,
                server_default=sa.func.now()),
            sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(
                ["group_permission_id"],
                ["group_permissions.id"],
                ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["group_role_id"], ["group_roles.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "group_role_id",
                "group_permission_id",
                name="uq_group_role_permission_pair"),
        )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("group_role_permission"):
        op.drop_table("group_role_permission")
