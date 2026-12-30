from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.core.database import Base


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("market IN ('US', 'IL')", name="companies_market"),
        CheckConstraint("reports IN ('domestic', 'foreign', 'none')", name="companies_reports"),
        CheckConstraint("(reports = 'none') = (sec_id IS NULL)", name="companies_sec_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    market: Mapped[str] = mapped_column(Text)
    sec_id: Mapped[int | None] = mapped_column(BigInteger)
    reports: Mapped[str] = mapped_column(Text)
    position: Mapped[int]  # its place in the owner's list
    # Set when the company is taken off the list. It is hidden, never deleted.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Report(Base):
    """An annual or quarterly report that a source told us about."""

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("company_id", "source", "sec_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(Text)
    sec_id: Mapped[int] = mapped_column(BigInteger)  # whose reports these are, for the source
    number: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(Text)
    filed_on: Mapped[date]
    period_end: Mapped[date | None]
    url: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Figure(Base):
    """One value as one report stated it. Never deleted, and its value never changes."""

    __tablename__ = "figures"
    __table_args__ = (
        CheckConstraint(
            "measure IN ('sales', 'operating_profit', 'net_profit', 'operating_cash_flow')",
            name="figures_measure",
        ),
        CheckConstraint("span IN ('year', 'quarter')", name="figures_span"),
        CheckConstraint("period_start < period_end", name="figures_period"),
        UniqueConstraint(
            *("report_id", "measure", "span", "period_start", "period_end", "currency", "value")
        ),
        # The database itself refuses a second figure for the same period.
        Index(
            "figures_one_current",
            *("company_id", "measure", "span", "period_end"),
            unique=True,
            postgresql_where=text("replaced_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    measure: Mapped[str] = mapped_column(Text)
    span: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    period_start: Mapped[date]
    period_end: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    stated_until: Mapped[date]  # when the last report that gives this same value was filed
    # Set when a later report gave another value, or the source no longer gives this one.
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    report: Mapped[Report] = relationship(lazy="joined", innerjoin=True)


class ReportReading(Base):
    """How the last reading of a company's reports went. One row per company."""

    __tablename__ = "report_readings"
    __table_args__ = (
        CheckConstraint(
            "coverage IN ('figures', 'unsupported', 'none')", name="report_readings_coverage"
        ),
    )

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    sec_id: Mapped[int] = mapped_column(BigInteger)  # another number on the list: a new start
    company_name: Mapped[str | None] = mapped_column(Text)  # as the source calls it
    coverage: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last success
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # of the last try; empty when it worked
