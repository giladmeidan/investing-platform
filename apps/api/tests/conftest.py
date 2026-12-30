from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text

from floor.core.database import make_engine


@pytest.fixture
def engine() -> Iterator[Engine]:
    """A real and empty PostgreSQL. Only `make test-database` has one."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("this test needs `@pytest.mark.database` and `make test-database`")
    engine = make_engine(url, connect_seconds=3)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    yield engine
    engine.dispose()
