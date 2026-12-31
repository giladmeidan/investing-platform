"""Locks in the database that last as long as their connection. Whoever stops lets go of them."""

from __future__ import annotations

from psycopg import Connection
from psycopg.rows import DictRow
from sqlalchemy import text
from sqlalchemy.orm import Session


def take(connection: Connection[DictRow], lock: int, number: int) -> bool:
    """False: somebody else has it. It never waits."""
    row = connection.execute(
        "SELECT pg_try_advisory_lock(%s, %s) AS mine", (lock, number)
    ).fetchone()
    return bool(row and row["mine"])


def is_held(session: Session, lock: int, number: int) -> bool:
    held = text(
        "SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND granted AND objsubid = 2"
        " AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        " AND classid = :lock AND objid = :number"
    )
    return session.scalar(held, {"lock": lock, "number": number}) is not None
