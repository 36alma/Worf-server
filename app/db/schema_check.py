"""Induláskori ellenőrzés: az app nem migrál, csak a várt sémaverzióval indul el."""
from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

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
