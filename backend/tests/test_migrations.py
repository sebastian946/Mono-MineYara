"""The migrations build exactly the schema in db/tables.py.

The full comparison needs PostgreSQL (pgvector types do not reflect on SQLite): it runs when
TEST_DATABASE_URL is set, as in CI. On SQLite the migrations are only applied and reverted.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import db.tables  # noqa: F401
from db.db import Base

BACKEND = Path(__file__).resolve().parent.parent


def alembic_config(connection) -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.attributes["connection"] = connection
    config.attributes["configure_logger"] = False
    return config


def reset(connection) -> None:
    Base.metadata.drop_all(connection)
    connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    connection.commit()


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs PostgreSQL (TEST_DATABASE_URL)")
def test_migrations_match_the_tables_on_postgres():
    engine = create_engine(os.environ["TEST_DATABASE_URL"])
    with engine.connect() as connection:
        reset(connection)
        command.upgrade(alembic_config(connection), "head")
        connection.commit()
        diff = compare_metadata(MigrationContext.configure(connection, opts={"compare_type": True}), Base.metadata)
        assert diff == [], f"db/tables.py and the migrations differ: {diff}"
        command.downgrade(alembic_config(connection), "base")
        connection.commit()
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}
        reset(connection)
    engine.dispose()


def test_migrations_apply_and_revert_on_sqlite(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.connect() as connection:
        command.upgrade(alembic_config(connection), "head")
        connection.commit()
        tables = set(inspect(connection).get_table_names())
        assert set(Base.metadata.tables) <= tables
        command.downgrade(alembic_config(connection), "base")
        connection.commit()
        assert set(inspect(connection).get_table_names()) <= {"alembic_version"}
    engine.dispose()
