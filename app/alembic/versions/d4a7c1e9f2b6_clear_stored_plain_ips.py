"""clear plain client IPs stored earlier

A 0. fázis óta az app nem ment nyílt IP-t; ez a korábban eltároltakat törli. Visszaállítani nem lehet.

Revision ID: d4a7c1e9f2b6
Revises: c9f2a6d8e1b4
Create Date: 2027-01-01

"""
from typing import Sequence, Union

from alembic import op

revision: str = "d4a7c1e9f2b6"
down_revision: Union[str, None] = "c9f2a6d8e1b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("account_security_logs", "devices", "files_audit_logs")


def upgrade() -> None:
    for table in _TABLES:
        op.execute(f"UPDATE {table} SET ip_address = NULL WHERE ip_address IS NOT NULL")  # nosec B608


def downgrade() -> None:
    """A törölt IP-k nem állíthatók vissza."""
