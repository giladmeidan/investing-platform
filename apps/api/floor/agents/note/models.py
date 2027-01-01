from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Numeric, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.companies.models import Announcement, AnnouncementPassage, Company, Figure, Report
from floor.core.database import Base


class DailyNote(Base):
    """The note about one trading day. Code writes its lines and events at once, and they stay as
    they are. The editor's sentences come after them, once."""

    __tablename__ = "daily_notes"
    __table_args__ = (
        CheckConstraint("since < day", name="daily_notes_since"),
        # quiet: there was nothing to write about, so no model was asked.
        CheckConstraint(
            "state IN ('quiet', 'writing', 'written', 'failed')", name="daily_notes_state"
        ),
        CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="daily_notes_problem"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(unique=True)  # the trading day it is about
    since: Mapped[
        date
    ]  # the day of the note before it, or for the first one the trading day before
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    unread: Mapped[list[str]] = mapped_column(ARRAY(Text))  # tickers the SEC gave nothing new for
    state: Mapped[str] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    run_id: Mapped[str] = mapped_column(Text, unique=True)  # of its AI calls, if there are any
    withheld: Mapped[int]  # passages that no model got, because they talk to a machine
    left_out: Mapped[int]  # sentences of the editor that are about no company with news
    cut: Mapped[bool]  # the editor did not get all of the text
    # How the sentences were made. Empty while there are none.
    prompts: Mapped[int | None]  # the version of our questions
    answered_by: Mapped[str | None] = mapped_column(Text)
    writer: Mapped[str | None] = mapped_column(Text)
    checker: Mapped[str | None] = mapped_column(Text)

    lines: Mapped[list[NoteLine]] = relationship(order_by="NoteLine.position", lazy="selectin")
    events: Mapped[list[NoteEvent]] = relationship(order_by="NoteEvent.position", lazy="selectin")
    sentences: Mapped[list[NoteSentence]] = relationship(
        order_by="NoteSentence.position", lazy="selectin"
    )


class NoteLine(Base):
    """An index, the dollar or a share: its last close before the note, beside the close that an
    earlier note told of. Both come from one reading, so a split never stands between them."""

    __tablename__ = "note_lines"
    __table_args__ = (
        CheckConstraint("kind IN ('index', 'dollar', 'share')", name="note_lines_kind"),
        CheckConstraint("(kind = 'share') = (company_id IS NOT NULL)", name="note_lines_company"),
        # new: a close that no note told of. same: none since then. missing: nothing usable.
        CheckConstraint("state IN ('new', 'same', 'missing')", name="note_lines_state"),
        CheckConstraint(
            "num_nonnulls(value, day, source, read_at)"
            " = CASE state WHEN 'missing' THEN 0 ELSE 4 END",
            name="note_lines_value",
        ),
        CheckConstraint(
            "(base_value IS NULL) = (base_day IS NULL) AND (base_day IS NULL OR state = 'new')",
            name="note_lines_base",
        ),
    )

    note_id: Mapped[int] = mapped_column(ForeignKey("daily_notes.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    symbol: Mapped[str] = mapped_column(Text)  # as in `price_series`
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    state: Mapped[str] = mapped_column(Text)
    currency: Mapped[str | None] = mapped_column(Text)  # empty: points
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    day: Mapped[date | None]
    base_value: Mapped[Decimal | None] = mapped_column(Numeric)
    base_day: Mapped[date | None]
    source: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company | None] = relationship(lazy="joined")


class NoteEvent(Base):
    """A new announcement or a new report. The database refuses to tell of one twice."""

    __tablename__ = "note_events"
    __table_args__ = (
        CheckConstraint("num_nonnulls(announcement_id, report_id) = 1", name="note_events_one"),
    )

    note_id: Mapped[int] = mapped_column(ForeignKey("daily_notes.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    announcement_id: Mapped[int | None] = mapped_column(ForeignKey("announcements.id"), unique=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), unique=True)

    company: Mapped[Company] = relationship(lazy="joined", innerjoin=True)
    announcement: Mapped[Announcement | None] = relationship(lazy="joined")
    report: Mapped[Report | None] = relationship(lazy="joined")


class NoteSentence(Base):
    """A sentence of the editor. One with a `finding` did not stand, and is no part of the note."""

    __tablename__ = "note_sentences"
    __table_args__ = (
        CheckConstraint(
            "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer', 'by_code')",
            name="note_sentences_finding",
        ),
    )

    note_id: Mapped[int] = mapped_column(ForeignKey("daily_notes.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    text: Mapped[str] = mapped_column(Text)
    quotes: Mapped[list[str]] = mapped_column(ARRAY(Text))  # by which the fact checker decided
    finding: Mapped[str | None] = mapped_column(Text)  # why it does not stand; empty: it stands
    why: Mapped[str] = mapped_column(Text)

    company: Mapped[Company] = relationship(lazy="joined", innerjoin=True)
    sources: Mapped[list[NoteSource]] = relationship(
        order_by="NoteSource.position", lazy="selectin"
    )


class NoteSource(Base):
    """What a sentence rests on: a passage of an announcement, or a figure."""

    __tablename__ = "note_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["note_id", "sentence"], ["note_sentences.note_id", "note_sentences.position"]
        ),
        ForeignKeyConstraint(
            ["announcement_id", "passage"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        CheckConstraint(
            "num_nonnulls(announcement_id, figure_id) = 1"
            " AND (announcement_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (url IS NULL)",
            name="note_sources_one",
        ),
    )

    note_id: Mapped[int] = mapped_column(primary_key=True)
    sentence: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    announcement_id: Mapped[int | None]
    passage: Mapped[int | None]
    figure_id: Mapped[int | None] = mapped_column(ForeignKey("figures.id"))
    url: Mapped[str | None] = mapped_column(Text)  # of a passage: opens the original there

    held: Mapped[AnnouncementPassage | None] = relationship(lazy="joined")
    figure: Mapped[Figure | None] = relationship(lazy="joined")
