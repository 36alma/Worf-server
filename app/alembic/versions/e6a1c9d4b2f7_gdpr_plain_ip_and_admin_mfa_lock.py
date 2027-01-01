"""Nyílt IP-k törlése és az admin fiókmódosításokat követő zárak oszlopai.

Az IP-értékek törlése NEM visszaállítható.

Revision ID: e6a1c9d4b2f7
Revises: b3d5f7a9c1e4
"""
from alembic import op
import sqlalchemy as sa

revision = "e6a1c9d4b2f7"
down_revision = "b3d5f7a9c1e4"
branch_labels = None
depends_on = None

_NOT_NULL_BEFORE = ("devices", "account_security_logs")
_IP_TABLES = (*_NOT_NULL_BEFORE, "files_audit_logs")
_USER_COLUMNS = ("mfa_disabled_by_admin_at", "owner_confirmation_required_at", "admin_email_changed_at")


def upgrade() -> None:
    for name in _USER_COLUMNS:
        op.add_column("users", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    for table in _NOT_NULL_BEFORE:
        op.alter_column(table, "ip_address", existing_type=sa.String(255), nullable=True)
    for table in _IP_TABLES:
        column = sa.table(table, sa.column("ip_address", sa.String))
        op.execute(column.update().where(column.c.ip_address.isnot(None)).values(ip_address=None))


def downgrade() -> None:
    for table in _NOT_NULL_BEFORE:
        column = sa.table(table, sa.column("ip_address", sa.String))
        op.execute(column.update().where(column.c.ip_address.is_(None)).values(ip_address=""))
        op.alter_column(table, "ip_address", existing_type=sa.String(255), nullable=False)
    for name in _USER_COLUMNS:
        op.drop_column("users", name)
