"""empty message

Revision ID: 397f7a234c8b
Revises: bc89c219208b
Create Date: 2026-02-22 18:31:18.903576

"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '397f7a234c8b'
down_revision: Union[str, Sequence[str], None] = 'bc89c219208b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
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

    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            """
            SELECT id, group_role_id, created_at, modified_at
            FROM group_permissions
            """
        )
    ).mappings().all()

    if rows:
        group_role_permission_table = sa.table(
            "group_role_permission",
            sa.column("id", sa.UUID()),
            sa.column("group_role_id", sa.UUID()),
            sa.column("group_permission_id", sa.UUID()),
            sa.column("created_at", sa.DateTime(timezone=True)),
            sa.column("modified_at", sa.DateTime(timezone=True)),
        )
        op.bulk_insert(
            group_role_permission_table,
            [
                {
                    "id": uuid.uuid4(),
                    "group_role_id": row["group_role_id"],
                    "group_permission_id": row["id"],
                    "created_at": row["created_at"],
                    "modified_at": row["modified_at"],
                }
                for row in rows
            ],
        )

    op.drop_constraint(
        op.f("group_permissions_group_id_fkey"),
        "group_permissions",
        type_="foreignkey")
    op.drop_constraint(
        op.f("group_permissions_group_role_id_fkey"),
        "group_permissions",
        type_="foreignkey")
    op.drop_column("group_permissions", "group_id")
    op.drop_column("group_permissions", "group_role_id")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "group_permissions",
        sa.Column(
            "group_role_id",
            sa.UUID(),
            autoincrement=False,
            nullable=True))
    op.add_column(
        "group_permissions",
        sa.Column(
            "group_id",
            sa.UUID(),
            autoincrement=False,
            nullable=True))

    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            WITH first_link AS (
                SELECT
                    grp.group_permission_id,
                    grp.group_role_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY grp.group_permission_id
                        ORDER BY grp.created_at NULLS LAST, grp.id
                    ) AS rn
                FROM group_role_permission grp
            )
            UPDATE group_permissions gp
            SET
                group_role_id = fl.group_role_id,
                group_id = gr.group_id
            FROM first_link fl
            JOIN group_roles gr ON gr.id = fl.group_role_id
            WHERE gp.id = fl.group_permission_id
              AND fl.rn = 1
            """
        )
    )

    null_count = bind.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM group_permissions
            WHERE group_role_id IS NULL OR group_id IS NULL
            """
        )
    ).scalar_one()
    if null_count:
        raise RuntimeError(
            "Downgrade nem biztonságos: vannak olyan group_permissions rekordok, "
            "amelyekhez nem rendelhető vissza group_id/group_role_id egyértelműen."
        )

    op.alter_column("group_permissions", "group_role_id", nullable=False)
    op.alter_column("group_permissions", "group_id", nullable=False)

    op.create_foreign_key(
        op.f("group_permissions_group_role_id_fkey"),
        "group_permissions",
        "group_roles",
        ["group_role_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("group_permissions_group_id_fkey"),
        "group_permissions",
        "groups",
        ["group_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_table("group_role_permission")
