"""OAuth 2.1 schema: kliens-metaadatok, token scope/audience, refresh family

Revision ID: d7f3a9c1e2b4
Revises: ce2f54dc995f
Create Date: 2026-07-13 00:00:00.000000

Additív, defenzív migráció (inspector-alapú, checkfirst) — bootoláskor minden indításkor
lefut, ezért idempotens. Nem tölt fel adatot: minden új oszlop nullable, a meglévő sorok
(pl. korábban auto-regisztrált kliensek) érintetlenek maradnak. A public kliensekhez a
`secret` oszlop nullable-re módosul.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d7f3a9c1e2b4"
down_revision: Union[str, Sequence[str], None] = "ce2f54dc995f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (oszlopnév, típus) párok táblánként. Minden új oszlop nullable=True.
_NEW_COLUMNS: dict[str, list[tuple[str, sa.types.TypeEngine]]] = {
    "oauth_clients": [
        ("redirect_uris", sa.JSON()),
        ("grant_types", sa.JSON()),
        ("scopes", sa.JSON()),
        ("token_endpoint_auth_method", sa.String(length=64)),
        ("client_type", sa.String(length=32)),
        ("client_id_issued_at", sa.DateTime(timezone=True)),
    ],
    "oauth_access_tokens": [
        ("scopes", sa.JSON()),
        ("audience", sa.Text()),
        ("act", sa.JSON()),
    ],
    "oauth_refresh_tokens": [
        ("family_id", sa.UUID()),
        ("client_id", sa.UUID()),
        ("scopes", sa.JSON()),
        ("replaced_by", sa.String(length=255)),
        ("rotated_at", sa.DateTime(timezone=True)),
    ],
}

_FAMILY_INDEX = "ix_oauth_refresh_tokens_family_id"

# account_security_logs (4. sáv: refresh-reuse -> perzisztens security audit-log). A tábla
# és a hozzá tartozó natív enum típusok eddig hiányoztak (a modell árva volt), itt jönnek létre.
_ASL_TABLE = "account_security_logs"
_ASL_ENUM_NAMES = (
    "accountsecuritylogsreason", "accountsecuritylogsaction", "accountsecuritylogstype")


def _existing_columns(inspector: sa.Inspector, table: str) -> set[str] | None:
    """A tábla oszlopnevei, vagy None, ha a tábla nem létezik."""
    if table not in inspector.get_table_names():
        return None
    return {c["name"] for c in inspector.get_columns(table)}


def _asl_enum(name: str) -> sa.Enum:
    """A modell enum-osztályát tükröző natív enum típus (szinkronban a Python-oldallal)."""
    from models.security.account_security_logs_model.accountsecuritylogsreason import (
        AccountSecurityLogsReason)
    from models.security.account_security_logs_model.accountsecuritylogsaction import (
        AccountSecurityLogsAction)
    from models.security.account_security_logs_model.accountsecuritylogstype import (
        AccountSecurityLogsType)
    mapping = {
        "accountsecuritylogsreason": AccountSecurityLogsReason,
        "accountsecuritylogsaction": AccountSecurityLogsAction,
        "accountsecuritylogstype": AccountSecurityLogsType,
    }
    return sa.Enum(mapping[name], name=name, native_enum=True, validate_strings=False)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for table, columns in _NEW_COLUMNS.items():
        existing = _existing_columns(inspector, table)
        if existing is None:
            continue
        for name, col_type in columns:
            if name not in existing:
                op.add_column(table, sa.Column(name, col_type, nullable=True))

    # A public kliensekhez a secret nem lehet kötelező.
    if _existing_columns(inspector, "oauth_clients") is not None:
        secret_col = next(
            (c for c in inspector.get_columns("oauth_clients") if c["name"] == "secret"), None)
        if secret_col is not None and not secret_col["nullable"]:
            op.alter_column(
                "oauth_clients", "secret",
                existing_type=sa.String(length=255), nullable=True)

    # family_id index a family-alapú visszavonáshoz (friss inspector a DDL után).
    inspector = sa.inspect(bind)
    if "oauth_refresh_tokens" in inspector.get_table_names():
        refresh_indexes = {i["name"] for i in inspector.get_indexes("oauth_refresh_tokens")}
        if _FAMILY_INDEX not in refresh_indexes:
            op.create_index(
                _FAMILY_INDEX, "oauth_refresh_tokens", ["family_id"], unique=False)

    # account_security_logs tábla + natív enum típusok (defenzív, idempotens).
    inspector = sa.inspect(bind)
    if _ASL_TABLE not in inspector.get_table_names():
        # Egy korábbi félkész futásból maradt enum típusok eltávolítása (a tábla nincs meg,
        # így semmi nem hivatkozik rájuk) — így a CREATE TYPE nem ütközik.
        for enum_name in _ASL_ENUM_NAMES:
            op.execute(sa.text(f"DROP TYPE IF EXISTS {enum_name}"))
        op.create_table(
            _ASL_TABLE,
            sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
            sa.Column("user_id", sa.UUID(as_uuid=True),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.TIMESTAMP(), nullable=False,
                      server_default=sa.func.now()),
            sa.Column("ip_address", sa.String(length=255), nullable=False),
            sa.Column("reason", _asl_enum("accountsecuritylogsreason"), nullable=False),
            sa.Column("action", _asl_enum("accountsecuritylogsaction"), nullable=False),
            sa.Column("type", _asl_enum("accountsecuritylogstype"), nullable=False),
        )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # account_security_logs tábla + enum típusok elbontása.
    if _ASL_TABLE in inspector.get_table_names():
        op.drop_table(_ASL_TABLE)
    for enum_name in _ASL_ENUM_NAMES:
        op.execute(sa.text(f"DROP TYPE IF EXISTS {enum_name}"))

    inspector = sa.inspect(bind)
    if "oauth_refresh_tokens" in inspector.get_table_names():
        refresh_indexes = {i["name"] for i in inspector.get_indexes("oauth_refresh_tokens")}
        if _FAMILY_INDEX in refresh_indexes:
            op.drop_index(_FAMILY_INDEX, table_name="oauth_refresh_tokens")

    for table, columns in _NEW_COLUMNS.items():
        existing = _existing_columns(inspector, table)
        if existing is None:
            continue
        for name, _col_type in columns:
            if name in existing:
                op.drop_column(table, name)

    # A `secret` NOT NULL-t szándékosan NEM állítjuk vissza: public kliensek NULL
    # secrettel létezhetnek, a downgrade nem kényszerítheti vissza a kötelezőséget.
