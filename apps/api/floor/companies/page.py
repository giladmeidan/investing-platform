"""Everything a company's page shows, from what is stored. What is missing is said, not filled."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.calculations.figures import growth, margin
from floor.companies.models import Company, Figure, Report, ReportReading
from floor.core.settings import Settings
from floor.sources.company_reports import Coverage, Problem


class ReportLink(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    form: str
    filed_on: date
    period_end: date | None
    url: str


class Value(BaseModel):
    value: Decimal
    currency: str
    read_at: datetime
    report: ReportLink
    corrected: bool  # an earlier report gave another value, which stays stored


class Ratio(BaseModel):
    """Calculated by us. Without a value, `why` says what is wrong."""

    value: float | None
    why: Literal["missing", "not_meaningful"] | None


class Period(BaseModel):
    label: str
    start: date | None  # empty for a year that no report gave figures for
    end: date
    sales: Value | None = None
    operating_profit: Value | None = None
    net_profit: Value | None = None
    operating_cash_flow: Value | None = None
    sales_growth: Ratio
    operating_margin: Ratio


class LastReading(BaseModel):
    company_name: str | None
    coverage: Coverage | None
    read_at: datetime | None
    tried_at: datetime
    problem: Problem | None


class CompanyPage(BaseModel):
    ticker: str
    name: str
    market: Literal["US", "IL"]
    reports: Literal["domestic", "foreign", "none"]
    reading: LastReading | None  # empty: never tried
    years: list[Period]  # newest first
    quarters: list[Period]
    latest_reports: list[ReportLink]
    without_figures: list[ReportLink]  # newer than the newest figures


type Row = tuple[date | None, date, str, dict[str, Value]]  # start, end, label, by measure


def page_of(session: Session, company: Company, settings: Settings) -> CompanyPage:
    held = session.get(ReportReading, company.id)
    # Figures of another number on the list belong to another company.
    reading = held if held and held.sec_id == company.sec_id else None
    figures: list[Figure] = []
    reports: list[Report] = []
    if reading:
        figures = list(
            session.scalars(
                select(Figure)
                .join(Figure.report)
                .where(Figure.company_id == company.id, Report.sec_id == company.sec_id)
            )
        )
        reports = list(
            session.scalars(
                select(Report)
                .where(Report.company_id == company.id, Report.sec_id == company.sec_id)
                .order_by(Report.filed_on.desc(), Report.number.desc())
            )
        )
    years = with_gaps(rows_of(figures, "year"))
    quarters = rows_of(figures, "quarter")
    return CompanyPage(
        ticker=company.ticker,
        name=company.name,
        market=company.market,  # type: ignore[arg-type]  # checked by the database
        reports=company.reports,  # type: ignore[arg-type]
        reading=LastReading.model_validate(reading, from_attributes=True) if reading else None,
        years=periods_of(years)[: settings.years_shown],
        quarters=periods_of(quarters)[: settings.quarters_shown],
        latest_reports=[
            ReportLink.model_validate(report) for report in reports[: settings.reports_shown]
        ],
        without_figures=[
            ReportLink.model_validate(report)
            for report in newer_than_figures(reports, years, quarters)
        ],
    )


def rows_of(figures: list[Figure], span: str) -> list[Row]:
    """The current figures by period, newest first."""
    mine = [figure for figure in figures if figure.span == span]
    replaced = [figure for figure in mine if figure.replaced_at]
    by_end: dict[date, Row] = {}
    for figure in mine:
        if figure.replaced_at:
            continue
        row = by_end.setdefault(
            figure.period_end, (figure.period_start, figure.period_end, figure.label, {})
        )
        row[3][figure.measure] = Value(
            value=figure.value,
            currency=figure.currency,
            read_at=figure.read_at,
            report=ReportLink.model_validate(figure.report),
            corrected=any(
                (old.measure, old.period_end, old.currency)
                == (figure.measure, figure.period_end, figure.currency)
                and old.value != figure.value
                and old.report.filed_on <= figure.report.filed_on
                for old in replaced
            ),
        )
    return [by_end[end] for end in sorted(by_end, reverse=True)]


def with_gaps(years: list[Row]) -> list[Row]:
    """A year without any figure gets its own empty place, so that nobody reads over it."""
    filled: list[Row] = []
    for row in years:
        while filled and (start := filled[-1][0] or year_before(filled[-1][1])):
            if (start - row[1]).days < 300:
                break
            end = start - timedelta(days=1)
            filled.append((None, end, str(int(filled[-1][2]) - 1), {}))
        filled.append(row)
    return filled


def year_before(end: date) -> date:
    return end - timedelta(days=364)


def periods_of(rows: list[Row]) -> list[Period]:
    found = []
    for start, end, label, values in rows:
        before: dict[str, Value] = next(
            (row[3] for row in rows if 350 <= (end - row[1]).days <= 380), {}
        )
        sales, profit = values.get("sales"), values.get("operating_profit")
        found.append(
            Period(
                label=label,
                start=start,
                end=end,
                **values,
                sales_growth=ratio(
                    [sales], sales and growth(sales.value, base(before.get("sales"), sales))
                ),
                operating_margin=ratio(
                    [sales, profit], profit and margin(profit.value, base(sales, profit))
                ),
            )
        )
    return found


def base(value: Value | None, other: Value) -> Decimal | None:
    """Never calculates across two currencies."""
    return value.value if value and value.currency == other.currency else None


def ratio(needed: list[Value | None], result: Decimal | Value | None) -> Ratio:
    if None in needed:
        return Ratio(value=None, why="missing")
    if not isinstance(result, Decimal):
        return Ratio(value=None, why="not_meaningful")
    return Ratio(value=float(result), why=None)


def newer_than_figures(
    reports: list[Report], years: list[Row], quarters: list[Row]
) -> Iterable[Report]:
    """The SEC has the report, but its figures are not in the data yet."""
    for quarterly, rows in ((False, years), (True, quarters)):
        newest = next(
            (one for one in reports if one.form.startswith("10-Q") is quarterly and one.period_end),
            None,
        )
        if newest and newest.period_end and rows:
            if newest.period_end > rows[0][1] + timedelta(days=7):
                yield newest
