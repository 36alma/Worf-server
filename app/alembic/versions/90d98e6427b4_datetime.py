"""Datetime

Revision ID: 90d98e6427b4
Revises: 46e318e440c0
Create Date: 2026-01-10 19:56:16.049916

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '90d98e6427b4'
down_revision: Union[str, Sequence[str], None] = '46e318e440c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop foreign key constraint first (adjust constraint name if different)
    try:
        op.drop_constraint(
            'role_permissions_permission_id_fkey',
            'role_permissions',
            type_='foreignkey')
    except BaseException:
        pass  # Constraint might not exist

    # Change permission_id from UUID to Integer
    # WARNING: This sets all existing values to NULL
    op.execute("""
        ALTER TABLE role_permissions
        ALTER COLUMN permission_id TYPE INTEGER
        USING NULL
    """)

    # Recreate foreign key constraint if needed
    # Uncomment and adjust table/column names as needed:
    # op.create_foreign_key(
    #     'role_permissions_permission_id_fkey',
    #     'role_permissions',
    #     'permissions',
    #     ['permission_id'],
    #     ['id']
    # )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop foreign key constraint first
    try:
        op.drop_constraint(
            'role_permissions_permission_id_fkey',
            'role_permissions',
            type_='foreignkey')
    except BaseException:
        pass  # Constraint might not exist

    # Change permission_id back from Integer to UUID
    # WARNING: This sets all existing values to NULL
    op.execute("""
        ALTER TABLE role_permissions
        ALTER COLUMN permission_id TYPE UUID
        USING NULL
    """)

    # Recreate foreign key constraint if needed
    # Uncomment and adjust table/column names as needed:
    # op.create_foreign_key(
    #     'role_permissions_permission_id_fkey',
    #     'role_permissions',
    #     'permissions',
    #     ['permission_id'],
    #     ['id']
    # )
