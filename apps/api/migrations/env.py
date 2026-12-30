"""Alembic runs this. floor/prepare.py hands it the open connection."""

from alembic import context

from floor.companies import models  # noqa: F401  (fills Base.metadata)
from floor.core.database import Base

context.configure(connection=context.config.attributes["connection"], target_metadata=Base.metadata)
with context.begin_transaction():
    context.run_migrations()
