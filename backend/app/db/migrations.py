from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.core.config import BASE_DIR


def migrate_database(engine: Engine) -> None:
    """Recognize the unversioned M1 database, then upgrade without deleting data."""
    config = Config()
    config.set_main_option("script_location", str(BASE_DIR / "migrations"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if "runtime_settings" in tables and "alembic_version" not in tables:
            command.stamp(config, "0001")
        command.upgrade(config, "head")
