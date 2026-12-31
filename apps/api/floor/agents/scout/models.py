from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.companies.models import Company
from floor.core.database import Base


class ScoutLook(Base):
    """One look at all companies for something worth working out. Kept as it was made."""

    __tablename__ = "scout_looks"
    __table_args__ = (
        CheckConstraint("kind IN ('weekly', 'between')", name="scout_looks_kind"),
        # quiet: nothing was new. unread: nothing was, but not all could be read. nobody:
        # something was new, at companies that could not be worked out.
        CheckConstraint(
            "outcome IN ('quiet', 'unread', 'nobody', 'none', 'chosen')", name="scout_looks_outcome"
        ),
        CheckConstraint(
            "(outcome IN ('quiet', 'unread', 'nobody')) = (run_id IS NULL)",
            name="scout_looks_asked",
        ),
        CheckConstraint("extract(isodow FROM week) = 6", name="scout_looks_week"),
        Index("scout_looks_of_week", "week"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    week: Mapped[date]  # the Saturday with which it began
    kind: Mapped[str] = mapped_column(Text)
    since: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # what is new came after it
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(Text, unique=True)  # of its AI calls; empty: none
    refused: Mapped[int]  # choices that code threw away
    prompts: Mapped[int | None]
    answered_by: Mapped[str | None] = mapped_column(Text)
    scout: Mapped[str | None] = mapped_column(Text)  # the models
    checker: Mapped[str | None] = mapped_column(Text)

    companies: Mapped[list[ScoutCompany]] = relationship(
        order_by="ScoutCompany.position", lazy="selectin"
    )


class ScoutCompany(Base):
    """What a look saw at one company, and what it made of it."""

    __tablename__ = "scout_companies"
    __table_args__ = (
        # not_now: it cannot be worked out, or was not read, and `why` says so in words of code.
        # limited: it files no reports, so it never can be worked out.
        CheckConstraint(
            "state IN ('nothing_new', 'open_idea', 'not_now', 'limited', 'passed_over', 'chosen')",
            name="scout_companies_state",
        ),
        CheckConstraint("(state = 'chosen') = (rank IS NOT NULL)", name="scout_companies_rank"),
        CheckConstraint(
            "state <> 'chosen' OR cardinality(named) > 0", name="scout_companies_named"
        ),
    )

    look_id: Mapped[int] = mapped_column(ForeignKey("scout_looks.id"), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    position: Mapped[int]
    state: Mapped[str] = mapped_column(Text)
    facts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # each a `shapes.Noted`
    rank: Mapped[int | None]
    named: Mapped[list[str]] = mapped_column(ARRAY(Text))  # the facts that the scout names
    why: Mapped[str] = mapped_column(Text)

    company: Mapped[Company] = relationship(lazy="joined", innerjoin=True)
