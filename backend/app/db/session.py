from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import BASE_DIR


def create_database(url: str) -> Engine:
    database_url = make_url(url)
    if database_url.get_backend_name() != "sqlite":
        raise ValueError("Lumi requires SQLite.")
    memory = database_url.database in (None, "", ":memory:")
    if not memory:
        path = (BASE_DIR / Path(database_url.database)).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        database_url = database_url.set(database=str(path))
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False, "timeout": 5},
        pool_pre_ping=True,
        **({"poolclass": StaticPool} if memory else {}),
    )

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _record):
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute("PRAGMA busy_timeout = 5000")
        finally:
            cursor.close()

    return engine


def make_session_factory(engine: Engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def session_scope(factory) -> Generator[Session, None, None]:
    with factory() as db:
        try:
            yield db
        except Exception:
            db.rollback()
            raise
