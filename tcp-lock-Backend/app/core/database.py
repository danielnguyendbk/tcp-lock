from collections.abc import Iterator
from functools import lru_cache
from os import environ

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def database_url():
    value = environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is required")
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("M2 requires a PostgreSQL database")
    return url.set(drivername="postgresql+psycopg")


@lru_cache
def engine():
    return create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)


def get_db() -> Iterator[Session]:
    with Session(engine()) as session:
        yield session
