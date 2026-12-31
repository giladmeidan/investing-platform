"""The connection to PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from floor.core.settings import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str, connect_seconds: int) -> Engine:
    # pre_ping: after the database was away, the first request gets a new connection.
    # hide_parameters: an error in the log never shows what was to be stored, such as a note.
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": connect_seconds},
    )


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return make_engine(settings.database_url, settings.database_connect_seconds)


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
