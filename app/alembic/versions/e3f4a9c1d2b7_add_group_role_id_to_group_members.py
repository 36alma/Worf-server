"""add group_role_id to group_members

Revision ID: e3f4a9c1d2b7
Revises: 9c8d7a6b5e4f
Create Date: 2026-04-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e3f4a9c1d2b7"
down_revision: Union[str, Sequence[str], None] = "9c8d7a6b5e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    group_members_columns = {column["name"] for column in inspector.get_columns("group_members")}
    fk_names = {fk["name"] for fk in inspector.get_foreign_keys("group_members") if fk.get("name")}
    index_names = {index["name"] for index in inspector.get_indexes("group_members")}

    if "group_role_id" not in group_members_columns:
        op.add_column("group_members", sa.Column("group_role_id", sa.UUID(), nullable=True))

    if "group_members_group_role_id_fkey" not in fk_names:
        op.create_foreign_key(
            "group_members_group_role_id_fkey",
            "group_members",
            "group_roles",
            ["group_role_id"],
            ["id"],
            ondelete="SET NULL",
        )

    if "ix_group_members_group_role_id" not in index_names:
        op.create_index(
            "ix_group_members_group_role_id",
            "group_members",
            ["group_role_id"],
            unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    group_members_columns = {column["name"] for column in inspector.get_columns("group_members")}
    fk_names = {fk["name"] for fk in inspector.get_foreign_keys("group_members") if fk.get("name")}
    index_names = {index["name"] for index in inspector.get_indexes("group_members")}

    if "ix_group_members_group_role_id" in index_names:
        op.drop_index("ix_group_members_group_role_id", table_name="group_members")

    if "group_members_group_role_id_fkey" in fk_names:
        op.drop_constraint("group_members_group_role_id_fkey", "group_members", type_="foreignkey")

    if "group_role_id" in group_members_columns:
        op.drop_column("group_members", "group_role_id")
