"""Induláskori ellenőrzés: az app nem migrál, csak a várt sémaverzióval indul el."""
from pathlib import Path

import datetime

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from db.session import engine

_SCRIPTS = Path(__file__).resolve().parents[1] / "alembic"


def check_schema_version() -> None:
    expected = set(ScriptDirectory(str(_SCRIPTS)).get_heads())
    with engine.connect() as connection:
        current = set(MigrationContext.configure(connection).get_current_heads())
    if current != expected:
        raise RuntimeError(
            f"Az adatbázis sémaverziója nem megfelelő (várt: {sorted(expected)}, talált: {sorted(current)}). "
            "Futtasd a migrációt: alembic upgrade head (Docker Compose: docker compose run --rm migrate).")


def check_audit_schema() -> None:
    """Bekapcsolt auditnál a sémának, az írási jognak és az e havi partícióknak meg kell lenniük,
    különben minden naplózott művelet (a belépés is) hibára futna."""
    month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m")
    with engine.connect() as connection:
        installed = connection.execute(text("SELECT to_regclass('audit.events') IS NOT NULL")).scalar()
        if not installed or not connection.execute(text(
                "SELECT has_any_column_privilege(current_user, 'audit.events', 'INSERT')")).scalar():
            raise RuntimeError("AUDIT_ENABLED=True, de az audit séma nincs telepítve vagy nem írható "
                               "(scripts/audit_schema.sql).")
        for category in ("security", "admin", "access_denied"):
            name = f"audit.events_{category}_{month}"
            if not connection.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": name}).scalar():
                raise RuntimeError(f"Hiányzik az e havi audit partíció: {name} (audit.maintain).")
