from db.base import Base
from logging.config import fileConfig
import os
import sys
from pathlib import Path

from sqlalchemy import engine_from_config, pool
from alembic import context

# --- PYTHONPATH FIX ---
sys.path.append(str(Path(__file__).resolve().parents[1]))

# --- IMPORT BASE + MINDEN MODEL ---
import models  # noqa: F401  # Ensure all model modules are imported

config = context.config

if config.config_file_name and os.path.exists(config.config_file_name):
    # Az app induláskor is futtat migrációt: a már létező loggereket (Loki) nem szabad letiltani.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# --- DB CONFIG ---
DB_TYPE = os.getenv("DB_TYPE", "mariadb").lower()
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS")
if not DB_PASS:
    raise ValueError("DB_PASS nincs beállítva. Kérlek, állítsd be a DB_PASS környezeti változót.")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "mydb")

if DB_TYPE in ("mysql", "mariadb"):
    database_url = f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
elif DB_TYPE == "postgresql":
    database_url = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
else:
    raise ValueError("Unsupported DB")

config.set_main_option("sqlalchemy.url", database_url)


def include_object(object_, name, type_, reflected, compare_to):
    """A keresőoszlopokat és -indexeket (`services/search`) kézi migráció kezeli, a modellekben nincsenek benne.
    E szűrő nélkül az autogenerate minden új migrációban eldobná őket."""
    if reflected and compare_to is None:
        if type_ == "column" and name in ("search_tsv", "search_title"):
            return False
        if type_ == "index" and name is not None and name.startswith("ix_search_"):
            return False
    return True


def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    section = config.get_section(config.config_ini_section)
    if section is None:
        section = {}
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
