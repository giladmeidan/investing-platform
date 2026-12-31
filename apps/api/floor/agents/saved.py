"""Where LangGraph keeps the state of a run, so that it goes on where it stopped (ADR-002).

Its tables are its own (`checkpoint...`), and a second record beside ours. Ours are the truth.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from sqlalchemy import Engine


def connect(engine: Engine) -> Connection[DictRow]:
    """A connection of its own, for as long as a run takes. Whoever asks for it closes it."""
    where: Any = engine.dialect.create_connect_args(engine.url)[1]
    return Connection.connect(
        **{**where, "connect_timeout": 3},
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    )


def saver(connection: Connection[DictRow]) -> PostgresSaver:
    # The state holds plain values only. No other type is ever made from what is stored.
    return PostgresSaver(connection, serde=JsonPlusSerializer(allowed_msgpack_modules=None))


def make_tables(engine: Engine) -> None:
    """Safe to repeat: it notes which of its changes were made."""
    with connect(engine) as connection:
        saver(connection).setup()
