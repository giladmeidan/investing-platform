"""What happens after an idea was logged. The database refuses any change of these rows, as it does
for the idea itself (migration 0017): a changed mind is a new row.

`IdeaFeedback.note` and `IdeaEnd.reason` are the owner's own words. They never go to a model or into
a log. No code that asks a model may import this folder, and a test holds that.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from floor.agents.ideas import models as ideas  # noqa: F401  (these rows point there)
from floor.core.database import Base


class IdeaEnd(Base):
    """An idea ends once: one of its tests was met, its time was up, or the owner ended it."""

    __tablename__ = "idea_ends"
    __table_args__ = (
        CheckConstraint("how IN ('wrong_if', 'time_up', 'you_saw', 'you')", name="idea_ends_how"),
        CheckConstraint("(how = 'wrong_if') = (test IS NOT NULL)", name="idea_ends_test"),
        CheckConstraint("(how = 'you') = (reason IS NOT NULL)", name="idea_ends_reason"),
        CheckConstraint(
            "(how IN ('wrong_if', 'time_up')) = (value IS NOT NULL)"
            " AND (value IS NULL) = (label IS NULL) AND (value IS NULL) = (source IS NULL)",
            name="idea_ends_value",
        ),
        ForeignKeyConstraint(["idea_id", "test"], ["idea_tests.idea_id", "idea_tests.position"]),
    )

    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), primary_key=True)
    how: Mapped[str] = mapped_column(Text)
    day: Mapped[date]  # when it happened, which can be long before it was found
    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    test: Mapped[int | None]  # the position of the one that was met
    # What decided: a close in the shares of the logged day, or a figure of a report.
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    currency: Mapped[str | None] = mapped_column(Text)  # empty with a value: a part, such as 0.12
    label: Mapped[str | None] = mapped_column(Text)  # its day or its period
    source: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)  # of the report
    # With a close: one share of the logged day was so many when this was found.
    times: Mapped[Decimal | None] = mapped_column(Numeric)
    # How each test stood, in their order. Empty: the idea ended before the day of that test.
    tests: Mapped[list[str | None]] = mapped_column(ARRAY(Text))
    reason: Mapped[str | None] = mapped_column(Text)  # the owner's words


class IdeaResult(Base):
    """How the share and the index did up to the end of an idea. Kept, because the source's prices
    only go back some years."""

    __tablename__ = "idea_results"
    __table_args__ = (
        CheckConstraint("close > 0 AND times > 0", name="idea_results_close"),
        CheckConstraint("index_from > 0 AND index_to > 0", name="idea_results_index"),
    )

    idea_id: Mapped[int] = mapped_column(ForeignKey("idea_ends.idea_id"), primary_key=True)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    day: Mapped[date]  # of the close: the end, or the last day before it with one
    close: Mapped[Decimal] = mapped_column(Numeric)
    times: Mapped[Decimal] = mapped_column(Numeric)  # one share of the logged day is so many
    index_name: Mapped[str] = mapped_column(Text)
    index_from: Mapped[Decimal] = mapped_column(Numeric)
    index_from_day: Mapped[date]
    index_to: Mapped[Decimal] = mapped_column(Numeric)
    index_to_day: Mapped[date]


class IdeaCheck(Base):
    """The owner's answer about what only they can check."""

    __tablename__ = "idea_checks"
    __table_args__ = (Index("idea_checks_idea", "idea_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    happened: Mapped[bool]


class IdeaFeedback(Base):
    """What the owner thinks of an idea. The newest row counts."""

    __tablename__ = "idea_feedback"
    __table_args__ = (
        CheckConstraint(
            "opinion IN ('useful', 'not_useful', 'knew_it')", name="idea_feedback_opinion"
        ),
        CheckConstraint(
            "reason IN ('new_to_me', 'both_sides', 'good_timing', 'weak_case', 'too_risky',"
            " 'wrong_time_frame', 'not_my_kind')",
            name="idea_feedback_reason",
        ),
        Index("idea_feedback_idea", "idea_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"))
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opinion: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)  # empty: none
