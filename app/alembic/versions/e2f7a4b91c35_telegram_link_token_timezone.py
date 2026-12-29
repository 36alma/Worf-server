"""telegramlinktoken időbélyegei időzónával

Revision ID: e2f7a4b91c35
Revises: c4d81f6a2e97
Create Date: 2026-12-29 12:00:00.000000

Az oszlopok időzóna nélküliek voltak, a kód viszont időzónás idővel hasonlít. `USING` nem kell: a Postgres a
munkamenet időzónája szerint alakít át, és beíráskor is ezt használta.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e2f7a4b91c35"
down_revision: Union[str, Sequence[str], None] = "c4d81f6a2e97"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS: dict[str, bool] = {"created_at": False, "expired_at": False, "used_at": True}


def upgrade() -> None:
    for name, nullable in COLUMNS.items():
        op.alter_column(
            "telegramlinktoken", name, existing_type=sa.DateTime(), type_=sa.DateTime(timezone=True),
            existing_nullable=nullable)


def downgrade() -> None:
    for name, nullable in COLUMNS.items():
        op.alter_column(
            "telegramlinktoken", name, existing_type=sa.DateTime(timezone=True), type_=sa.DateTime(),
            existing_nullable=nullable)
