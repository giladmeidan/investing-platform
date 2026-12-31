from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.companies.models import AnnouncementPassage, Company, Figure, ReportPassage
from floor.core.database import Base

Doing = Literal["reading", "writing", "challenging", "judging", "revising", "checking"]


class IdeaRun(Base):
    """One look for an idea. Its id is also that of its AI calls."""

    __tablename__ = "idea_runs"
    __table_args__ = (
        CheckConstraint("state IN ('running', 'done', 'failed')", name="idea_runs_state"),
        CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="idea_runs_problem"),
        CheckConstraint(
            "doing IN ('reading', 'writing', 'challenging', 'judging', 'revising', 'checking')",
            name="idea_runs_doing",
        ),
        Index("idea_runs_company", "company_id", "started_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    prompts: Mapped[int]  # the version of our questions
    made_from: Mapped[str] = mapped_column(Text)  # to know whether it can still go on
    state: Mapped[str] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    doing: Mapped[Doing | None] = mapped_column(Text)  # empty until its material is collected
    steps_done: Mapped[int]  # of the checks, once their number is known
    steps: Mapped[int | None]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Idea(Base):
    """What a look gave: a card with both sides, or no idea. The database refuses any change of
    this row and of the ones below it (migration 0016). What happens later gets rows elsewhere."""

    __tablename__ = "ideas"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('stands', 'doubts', 'rejected', 'none')", name="ideas_outcome"
        ),
        CheckConstraint("frame IN ('short', 'long')", name="ideas_frame"),
        CheckConstraint("(outcome = 'none') = (frame IS NULL)", name="ideas_none"),
        CheckConstraint("price > 0", name="ideas_price"),
        Index("ideas_company", "company_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("idea_runs.id"), unique=True)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(Text)  # the challenger's verdict, or none
    frame: Mapped[str | None] = mapped_column(Text)
    ends_on: Mapped[date | None]  # of the time frame
    event_on: Mapped[date | None]
    revised: Mapped[bool]
    # The last closing price when it was made.
    price: Mapped[Decimal] = mapped_column(Numeric)
    price_day: Mapped[date]
    price_currency: Mapped[str] = mapped_column(Text)
    price_source: Mapped[str] = mapped_column(Text)
    file_id: Mapped[int] = mapped_column(ForeignKey("company_files.id"))
    published: Mapped[list[str]] = mapped_column(ARRAY(Text))  # what was there to read
    unseen: Mapped[list[str]] = mapped_column(ARRAY(Text))  # what the floor could not see
    left_out: Mapped[int]  # sentences that the check by code removed
    withheld: Mapped[int]  # passages that no model got, because they talk to a machine
    prompts: Mapped[int]
    answered_by: Mapped[str] = mapped_column(Text)  # Anthropic, or an invented model
    reader: Mapped[str] = mapped_column(Text)  # the models
    analyst: Mapped[str] = mapped_column(Text)
    challenger: Mapped[str] = mapped_column(Text)
    checker: Mapped[str] = mapped_column(Text)

    company: Mapped[Company] = relationship(lazy="joined", innerjoin=True)
    sentences: Mapped[list[IdeaSentence]] = relationship(
        order_by="IdeaSentence.position", lazy="selectin"
    )
    tests: Mapped[list[IdeaTest]] = relationship(order_by="IdeaTest.position", lazy="selectin")


class IdeaSentence(Base):
    """One sentence of a card, also one that did not stand: `finding` then says why."""

    __tablename__ = "idea_sentences"
    __table_args__ = (
        CheckConstraint(
            "part IN ('reason', 'title', 'event', 'case', 'movers', 'watch', 'against',"
            " 'answers', 'verdict')",
            name="idea_sentences_part",
        ),
        CheckConstraint("kind IN ('fact', 'statement', 'view')", name="idea_sentences_kind"),
        CheckConstraint("holds IN ('holds', 'weak', 'fails')", name="idea_sentences_holds"),
    )

    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    part: Mapped[str] = mapped_column(Text)
    point: Mapped[int]
    kind: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    holds: Mapped[str | None] = mapped_column(Text)  # the challenger on this point
    finding: Mapped[str | None] = mapped_column(Text)  # empty: it stands
    why: Mapped[str] = mapped_column(Text)
    quotes: Mapped[list[str]] = mapped_column(ARRAY(Text))  # the words by which it stands

    sources: Mapped[list[IdeaSource]] = relationship(
        order_by="IdeaSource.position", lazy="selectin"
    )


class IdeaSource(Base):
    """A passage of a report or of an announcement, or a stored figure."""

    __tablename__ = "idea_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["idea_id", "sentence"], ["idea_sentences.idea_id", "idea_sentences.position"]
        ),
        ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        ForeignKeyConstraint(
            ["announcement_id", "announcement_passage"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        CheckConstraint(
            "num_nonnulls(text_id, announcement_id, figure_id) = 1"
            " AND (text_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (announcement_passage IS NULL)",
            name="idea_sources_one",
        ),
    )

    idea_id: Mapped[int] = mapped_column(primary_key=True)
    sentence: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    text_id: Mapped[int | None]
    passage: Mapped[int | None]
    announcement_id: Mapped[int | None]
    announcement_passage: Mapped[int | None]
    figure_id: Mapped[int | None] = mapped_column(ForeignKey("figures.id"))

    figure: Mapped[Figure | None] = relationship(lazy="joined")
    held: Mapped[ReportPassage | None] = relationship(lazy="joined")
    announced: Mapped[AnnouncementPassage | None] = relationship(lazy="joined")


class IdeaTest(Base):
    """The idea is wrong when the measure is below the value by a day. The value is the floor's own
    judgement, and `from_value` the newest one when the idea was made."""

    __tablename__ = "idea_tests"
    __table_args__ = (
        CheckConstraint(
            "measure IN ('closing_price', 'sales', 'operating_profit', 'net_profit',"
            " 'operating_cash_flow', 'sales_growth', 'operating_margin')",
            name="idea_tests_measure",
        ),
        CheckConstraint("span IN ('day', 'year', 'quarter')", name="idea_tests_span"),
        CheckConstraint("way = 'below'", name="idea_tests_way"),
    )

    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    measure: Mapped[str] = mapped_column(Text)
    span: Mapped[str] = mapped_column(Text)
    way: Mapped[str] = mapped_column(Text)
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str | None] = mapped_column(Text)  # empty: a part, such as 0.12
    from_value: Mapped[Decimal] = mapped_column(Numeric)
    from_label: Mapped[str] = mapped_column(Text)
    by: Mapped[date]
