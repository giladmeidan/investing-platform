"""Runs before the app at each start: checks the list, updates the database, takes the list in.

The list comes first, so that a mistake in it changes nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from floor.agents.saved import make_tables
from floor.companies.list_file import ListError, choose_file, read_list
from floor.companies.store import take_in
from floor.core.database import get_engine
from floor.core.settings import get_settings

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def migrate(engine: Engine, revision: str = "head") -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def prepare(engine: Engine, companies_file: str) -> str:
    path, sentence = choose_file(companies_file)
    listed = read_list(path)
    migrate(engine)
    make_tables(engine)
    with Session(engine) as session, session.begin():
        take_in(session, listed)
    return f"{sentence} ({len(listed)} companies)"


def main() -> int:
    try:
        print(prepare(get_engine(), get_settings().companies_file))
    except ListError as error:
        print(error, file=sys.stderr)
        return 1
    except OperationalError as error:
        print(f"The database is not answering: {error.orig}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
