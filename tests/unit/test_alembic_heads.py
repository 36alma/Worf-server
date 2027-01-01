"""A `migrate` szolgáltatás `alembic upgrade head`-et futtat: két head esetén az elbukik, és az app sem indul el."""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def test_migrations_have_a_single_head():
    config = Config()
    config.set_main_option("script_location", str(APP_DIR / "alembic"))

    heads = ScriptDirectory.from_config(config).get_heads()

    assert len(heads) == 1, f"Több alembic head: {heads} - merge revízió kell."
