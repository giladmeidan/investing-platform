from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.agents.note import models as notes  # noqa: F401  (`note_id` points there)
from floor.companies.models import Company
from floor.core.database import Base


class FloorRun(Base):
    """One pass over all companies: the daily one, or the files that the owner asked for."""

    __tablename__ = "floor_runs"
    __table_args__ = (
        CheckConstraint("kind IN ('daily', 'files')", name="floor_runs_kind"),
        CheckConstraint("(kind = 'daily') = (due_at IS NOT NULL)", name="floor_runs_due"),
        CheckConstraint("why IN ('switched_off', 'overtaken')", name="floor_runs_why"),
        CheckConstraint("why IS NULL OR ended_at IS NOT NULL", name="floor_runs_ended"),
        # The database itself refuses a second run for one day, and a second open one of a kind.
        Index("floor_runs_one_a_day", "due_at", unique=True),
        Index(
            "floor_runs_one_open", "kind", unique=True, postgresql_where=text("ended_at IS NULL")
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    missed: Mapped[int]  # days before this one that had no run
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    why: Mapped[str | None] = mapped_column(Text)  # it ended early; empty: it did not

    steps: Mapped[list[FloorStep]] = relationship(order_by="FloorStep.position", lazy="selectin")


class FloorStep(Base):
    """One thing that a run does for one company."""

    __tablename__ = "floor_steps"
    __table_args__ = (
        CheckConstraint(
            "what IN ('dollar', 'reports', 'prices', 'news', 'file', 'announcements', 'indexes',"
            " 'note')",
            name="floor_steps_what",
        ),
        CheckConstraint(
            "(what IN ('dollar', 'indexes', 'note')) = (company_id IS NULL)",
            name="floor_steps_company",
        ),
        # open: not finished. put_off: not tried, for a reason that is not the company's.
        # dropped: the run ended before it.
        CheckConstraint(
            "state IN ('open', 'done', 'failed', 'put_off', 'dropped')", name="floor_steps_state"
        ),
        CheckConstraint(
            "state IN ('open', 'dropped') OR note IS NOT NULL", name="floor_steps_note"
        ),
        Index("floor_steps_company_what", "company_id", "what"),
    )

    run_id: Mapped[int] = mapped_column(ForeignKey("floor_runs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    what: Mapped[str] = mapped_column(Text)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    state: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)  # how it ended, one of the words of page.py
    # Of a file: the reports that asked for it, to count the tries for them.
    reports: Mapped[str | None] = mapped_column(Text)
    file_run_id: Mapped[str | None] = mapped_column(ForeignKey("file_runs.id"))
    note_id: Mapped[int | None] = mapped_column(ForeignKey("daily_notes.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company | None] = relationship(lazy="joined")


class FloorSwitch(Base):
    """Are automatic runs on? No row before the owner first used the switch."""

    __tablename__ = "floor_switch"
    __table_args__ = (CheckConstraint("id = 1", name="floor_switch_one"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    automatic: Mapped[bool]
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
