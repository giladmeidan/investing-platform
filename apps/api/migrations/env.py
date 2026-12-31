"""Alembic runs this. floor/prepare.py hands it the open connection."""

from alembic import context

from floor.agents import models  # noqa: F401  (fills Base.metadata, with the companies' tables)
from floor.agents.ideas import models as idea_models  # noqa: F401
from floor.agents.scout import models as scout_models  # noqa: F401
from floor.core.database import Base
from floor.llm import models as llm_models  # noqa: F401
from floor.record import models as record_models  # noqa: F401

context.configure(connection=context.config.attributes["connection"], target_metadata=Base.metadata)
with context.begin_transaction():
    context.run_migrations()
