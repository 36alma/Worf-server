"""login protection: no plaintext IPs in banned_ips and locked_users

Revision ID: b7e1c4a9d2f3
Revises: a4d8e2f6c1b9
Create Date: 2027-01-01

A két tábla eddig nem volt használatban, ezért az oszlopcseréhez nem kell adatot átvinni.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7e1c4a9d2f3"
down_revision: Union[str, Sequence[str], None] = "a4d8e2f6c1b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM banned_ips")  # a nyílt IP-s sorokból nem lenne lenyomat
    op.drop_column("banned_ips", "id_address")
    op.add_column("banned_ips", sa.Column("ip_hmac", sa.LargeBinary(), nullable=False))
    op.add_column("banned_ips", sa.Column("ip_sealed", sa.LargeBinary(), nullable=True))
    op.add_column("banned_ips", sa.Column("scope", sa.String(8), nullable=False, server_default="all"))
    op.create_index("ix_banned_ips_ip_hmac", "banned_ips", ["ip_hmac"])

    op.drop_column("locked_users", "ip_address")
    op.add_column("locked_users", sa.Column("locked_by", sa.UUID(), nullable=True))
    op.add_column("locked_users", sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_locked_users_locked_by", "locked_users", "users", ["locked_by"], ["id"],
                          ondelete="SET NULL")
    op.create_index("ix_locked_users_user_id", "locked_users", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_locked_users_user_id", table_name="locked_users")
    op.drop_constraint("fk_locked_users_locked_by", "locked_users", type_="foreignkey")
    op.drop_column("locked_users", "lifted_at")
    op.drop_column("locked_users", "locked_by")
    op.add_column("locked_users", sa.Column("ip_address", sa.String(255), nullable=True))

    op.execute("DELETE FROM banned_ips")
    op.drop_index("ix_banned_ips_ip_hmac", table_name="banned_ips")
    op.drop_column("banned_ips", "scope")
    op.drop_column("banned_ips", "ip_sealed")
    op.drop_column("banned_ips", "ip_hmac")
    op.add_column("banned_ips", sa.Column("id_address", sa.String(255), nullable=False))
