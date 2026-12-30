from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Index, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from floor.core.database import Base


class AiCall(Base):
    """One call to a model. Written before the call, and never deleted."""

    __tablename__ = "ai_calls"
    __table_args__ = (
        CheckConstraint("purpose IN ('run', 'test')", name="ai_calls_purpose"),
        CheckConstraint(
            "state IN ('open', 'answered', 'failed', 'unknown', 'stopped')", name="ai_calls_state"
        ),
        CheckConstraint("cost >= 0", name="ai_calls_cost"),
        CheckConstraint("state <> 'stopped' OR cost = 0", name="ai_calls_stopped"),
        Index("ai_calls_asked_at", "asked_at"),
        Index("ai_calls_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(Text)
    agent: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    # open: no answer yet. answered: usable. failed: not usable, or not done, at a known cost.
    # unknown: the answer never came. stopped: a limit left no room, so it was not made.
    state: Mapped[str] = mapped_column(Text)
    # What counts toward the limits, in US dollars: the highest possible one, until the real
    # one is known.
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 10))
    max_tokens: Mapped[int]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    problem: Mapped[str | None] = mapped_column(Text)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
