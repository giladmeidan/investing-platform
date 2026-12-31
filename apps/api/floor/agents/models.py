from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.companies.models import Figure, ReportPassage, ReportText
from floor.core.database import Base


class FileRun(Base):
    """One pass of the analyst over a company's reports. Its id is also that of its AI calls."""

    __tablename__ = "file_runs"
    __table_args__ = (
        CheckConstraint("state IN ('running', 'done', 'failed')", name="file_runs_state"),
        CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="file_runs_problem"),
        Index("file_runs_company", "company_id", "started_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    prompts: Mapped[int]  # the version of our questions
    text_ids: Mapped[str] = mapped_column(Text)  # what it reads, to know whether to go on with it
    state: Mapped[str] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    steps_done: Mapped[int]
    steps: Mapped[int | None]  # empty until it is planned
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CompanyFile(Base):
    """One version of a company's file. Never changed and never deleted."""

    __tablename__ = "company_files"
    __table_args__ = (Index("company_files_company", "company_id", "made_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("file_runs.id"), unique=True)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    prompts: Mapped[int]
    answered_by: Mapped[str] = mapped_column(Text)  # Anthropic, or an invented model
    reader: Mapped[str] = mapped_column(Text)  # the models
    writer: Mapped[str] = mapped_column(Text)
    left_out: Mapped[int]  # sentences that the check by code removed
    withheld: Mapped[int]  # passages that no model got, because they talk to a machine

    texts: Mapped[list[FileText]] = relationship(order_by="FileText.text_id", lazy="selectin")
    sentences: Mapped[list[FileSentence]] = relationship(
        order_by="FileSentence.position", lazy="selectin"
    )


class FileText(Base):
    """A report that a file was made from."""

    __tablename__ = "file_texts"

    file_id: Mapped[int] = mapped_column(ForeignKey("company_files.id"), primary_key=True)
    text_id: Mapped[int] = mapped_column(ForeignKey("report_texts.id"), primary_key=True)

    text: Mapped[ReportText] = relationship(lazy="joined", innerjoin=True)


class FileSentence(Base):
    __tablename__ = "file_sentences"
    __table_args__ = (
        CheckConstraint(
            "section IN ('business', 'earning', 'changes', 'risks')", name="file_sentences_section"
        ),
    )

    file_id: Mapped[int] = mapped_column(ForeignKey("company_files.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    section: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)

    sources: Mapped[list[FileSource]] = relationship(
        order_by="FileSource.position", lazy="selectin"
    )


class FileSource(Base):
    """What a sentence rests on: one passage of a report, or one stored figure."""

    __tablename__ = "file_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["file_id", "sentence"], ["file_sentences.file_id", "file_sentences.position"]
        ),
        ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        CheckConstraint(
            "num_nonnulls(text_id, passage) = 2 AND figure_id IS NULL"
            " OR num_nonnulls(text_id, passage) = 0 AND figure_id IS NOT NULL",
            name="file_sources_one",
        ),
    )

    file_id: Mapped[int] = mapped_column(primary_key=True)
    sentence: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    text_id: Mapped[int | None]
    passage: Mapped[int | None]
    figure_id: Mapped[int | None] = mapped_column(ForeignKey("figures.id"))

    figure: Mapped[Figure | None] = relationship(lazy="joined")
    held: Mapped[ReportPassage | None] = relationship(lazy="joined")
