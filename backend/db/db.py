"""Database connection: engine, sessions and table creation.

Routes get a session with `Depends(get_session)` and pass it to the functions in db/crud.py.
The session is synchronous, so declare those routes with `def`, not `async def`: FastAPI then
runs them in a thread pool and a slow query does not block the server.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from settings.settings import settings


class Base(DeclarativeBase):
    """Parent of every table class in db/tables.py."""


@lru_cache
def get_engine() -> Engine:
    """Build the engine on first use, so importing this module does not need the database."""
    return create_engine(settings.database_url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    # Objects are re-read from the database after each commit (the default), so what a create
    # returns is exactly what a later read returns, e.g. amounts with their two decimals.
    return sessionmaker(bind=get_engine())


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, closed when the request ends."""
    with get_session_factory()() as session:
        yield session


def init_db() -> None:
    """Create the tables that do not exist yet. Existing tables are left untouched."""
    import db.tables  # noqa: F401  (importing registers the tables on Base)

    Base.metadata.create_all(get_engine())
