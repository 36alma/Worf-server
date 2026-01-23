"""empty message

Revision ID: 6c1d44523dfc
Revises: a4aff82761fd
Create Date: 2026-01-23 20:50:38.963114

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '6c1d44523dfc'
down_revision: Union[str, Sequence[str], None] = 'a4aff82761fd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Drop the old column
    op.drop_column('role_permissions', 'permission_id')
    
    # Add it back as UUID
    op.add_column('role_permissions', 
                  sa.Column('permission_id', postgresql.UUID(as_uuid=True), nullable=False))
    
    # Now create the foreign key
    op.create_foreign_key(None, 'role_permissions', 'permissions', 
                         ['permission_id'], ['id'], ondelete='CASCADE')


def downgrade() -> None:
    """Downgrade schema."""
    # Drop the foreign key first
    op.drop_constraint(None, 'role_permissions', type_='foreignkey')
    
    # Drop the UUID column
    op.drop_column('role_permissions', 'permission_id')
    
    # Add it back as integer
    op.add_column('role_permissions', 
                  sa.Column('permission_id', sa.Integer(), nullable=False))