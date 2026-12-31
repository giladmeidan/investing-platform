from __future__ import annotations

from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.companies.models import AnnouncementPassage, Company, Figure, ReportPassage
from floor.core.database import Base

Doing = Literal["understanding", "answering", "checking"]


class AskQuestion(Base):
    """One question of the owner and how it was answered. Its id is also that of its AI calls.
    Hidden, never deleted."""

    __tablename__ = "ask_questions"
    __table_args__ = (
        CheckConstraint("state IN ('running', 'done', 'failed')", name="ask_questions_state"),
        CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="ask_questions_problem"),
        CheckConstraint(
            "outcome IN ('answered', 'partly', 'unseen', 'nothing_stood')",
            name="ask_questions_outcome",
        ),
        CheckConstraint("(state = 'done') = (outcome IS NOT NULL)", name="ask_questions_end"),
        Index("ask_questions_asked", "asked_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    question: Mapped[str] = mapped_column(Text)
    prompts: Mapped[int]  # the version of our questions to the models
    answered_by: Mapped[str] = mapped_column(Text)  # Anthropic, or an invented model
    reader: Mapped[str] = mapped_column(Text)  # the models
    writer: Mapped[str] = mapped_column(Text)
    checker: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    doing: Mapped[Doing] = mapped_column(Text)
    steps_done: Mapped[int]
    steps: Mapped[int | None]  # empty until it is known how many sentences to check
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(Text)
    advice: Mapped[bool]  # it asked what to do with a share, so it gets both sides
    searched: Mapped[list[str]] = mapped_column(ARRAY(Text))  # what was looked through, in words
    unseen: Mapped[list[str]] = mapped_column(ARRAY(Text))  # what the floor cannot see, in words
    withheld: Mapped[int]  # passages that no model got, because they talk to a machine
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sentences: Mapped[list[AskSentence]] = relationship(
        order_by="AskSentence.position", lazy="selectin"
    )


class AskSentence(Base):
    """A sentence of an answer. One with a `finding` did not stand, and is no part of it."""

    __tablename__ = "ask_sentences"
    __table_args__ = (
        CheckConstraint("side IN ('none', 'for', 'against')", name="ask_sentences_side"),
        CheckConstraint(
            "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer', 'by_code')",
            name="ask_sentences_finding",
        ),
    )

    question_id: Mapped[str] = mapped_column(ForeignKey("ask_questions.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    side: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    # The words of its passages by which the fact checker decided.
    quotes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    finding: Mapped[str | None] = mapped_column(Text)  # why it does not stand; empty: it stands
    why: Mapped[str] = mapped_column(Text)

    company: Mapped[Company] = relationship(lazy="joined", innerjoin=True)
    sources: Mapped[list[AskSource]] = relationship(order_by="AskSource.position", lazy="selectin")


class AskSource(Base):
    """What a sentence rests on: a passage of a report or of an announcement, or a figure."""

    __tablename__ = "ask_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["question_id", "sentence"], ["ask_sentences.question_id", "ask_sentences.position"]
        ),
        ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        ForeignKeyConstraint(
            ["announcement_id", "announced"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        CheckConstraint(
            "num_nonnulls(text_id, announcement_id, figure_id) = 1"
            " AND (text_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (announced IS NULL)"
            " AND (figure_id IS NULL) = (url IS NOT NULL)",
            name="ask_sources_one",
        ),
    )

    question_id: Mapped[str] = mapped_column(Text, primary_key=True)
    sentence: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    text_id: Mapped[int | None]
    passage: Mapped[int | None]
    announcement_id: Mapped[int | None]
    announced: Mapped[int | None]  # the number of the passage in the announcement
    figure_id: Mapped[int | None] = mapped_column(ForeignKey("figures.id"))
    url: Mapped[str | None] = mapped_column(Text)  # of a passage: opens the original there

    held: Mapped[ReportPassage | None] = relationship(lazy="joined")
    told: Mapped[AnnouncementPassage | None] = relationship(lazy="joined")
    figure: Mapped[Figure | None] = relationship(lazy="joined")
