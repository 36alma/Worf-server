"""oauth_access_tokens: nullable client_id + cimd_client_id (CIMD support, Phase 3)

Revision ID: 22f60da0c364
Revises: 9b2f5e6a1c3d
Create Date: 2026-08-28 00:00:00.000000

CIMD (Client ID Metadata Document, docs/oauth_cimd_migration_terv_hu.md) klienseknek
nincs `oauth_clients` sora — a régi `client_id` FK/NOT NULL kényszer emiatt sosem
engedett volna nekik access tokent kiadni (DB IntegrityError). Ez a migráció:

- `oauth_access_tokens.client_id`-t nullable-re lazítja (az FK marad, csak NOT NULL-t
  vesz le — DCR/kézi kliensek viselkedése változatlan, azoknál továbbra is mindig
  kitöltött),
- felvesz egy `cimd_client_id` (TEXT, nullable, FK NÉLKÜL) oszlopot a CIMD client_id URL
  tárolására, amikor `client_id` NULL,
- egy CHECK constraint-tel kikényszeríti, hogy a kettő közül PONTOSAN egy legyen
  kitöltve minden soron (sose mindkettő, sose egyik se).

Additív, defenzív (inspector-alapú, checkfirst) — idempotens, minden induláskor
lefuttatható. A meglévő sorok (mindegyiknél client_id kitöltött, cimd_client_id NULL)
a CHECK constraint-nek is megfelelnek, nincs adatmigráció.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "22f60da0c364"
down_revision: Union[str, Sequence[str], None] = "9b2f5e6a1c3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "oauth_access_tokens"
_CHECK_NAME = "ck_oauth_access_tokens_client_xor_cimd_client"


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns(_TABLE)}

    if "cimd_client_id" not in columns:
        op.add_column(_TABLE, sa.Column("cimd_client_id", sa.Text(), nullable=True))

    client_id_col = next(
        (c for c in inspector.get_columns(_TABLE) if c["name"] == "client_id"), None)
    if client_id_col is not None and not client_id_col["nullable"]:
        op.alter_column(_TABLE, "client_id", existing_type=sa.UUID(as_uuid=True), nullable=True)

    checks = {c["name"] for c in inspector.get_check_constraints(_TABLE)}
    if _CHECK_NAME not in checks:
        op.create_check_constraint(
            _CHECK_NAME, _TABLE,
            "(client_id IS NOT NULL) != (cimd_client_id IS NOT NULL)")


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    checks = {c["name"] for c in inspector.get_check_constraints(_TABLE)}
    if _CHECK_NAME in checks:
        op.drop_constraint(_CHECK_NAME, _TABLE, type_="check")

    columns = {c["name"] for c in inspector.get_columns(_TABLE)}
    if "cimd_client_id" in columns:
        op.drop_column(_TABLE, "cimd_client_id")

    # A `client_id` NOT NULL-t szándékosan NEM állítjuk vissza — ugyanaz a minta, mint a
    # d7f3a9c1e2b4 migrációban a `secret` oszlopnál: ha időközben CIMD-kliens tokenje jött
    # létre NULL client_id-vel, a visszaállítás elbukna/adatvesztéssel járna.
