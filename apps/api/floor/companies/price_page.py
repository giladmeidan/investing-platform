"""What the screens show about a share's price, from what is stored. Missing is said, not filled."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from floor.calculations.figures import growth
from floor.calculations.prices import (
    Dated,
    converted,
    months_before,
    on_or_before,
    weekdays_before,
)
from floor.companies.models import Company, PriceSeries
from floor.companies.price_reading import DOLLAR, current, series_of
from floor.core.settings import Settings
from floor.sources.prices import Currency, PriceProblem

Span = Literal["month", "year", "five_years"]
MONTHS: dict[Span, int] = {"month": 1, "year": 12, "five_years": 60}


class PriceReading(BaseModel):
    source: str | None
    name: str | None
    read_at: datetime | None
    tried_at: datetime | None
    problem: PriceProblem | None


class Change(BaseModel):
    """Calculated by us, against the price of `since`. Without a value: not enough history."""

    value: float | None
    since: date | None


class Rate(BaseModel):
    """Shekels for one dollar."""

    value: Decimal
    day: date


class LastPrice(BaseModel):
    value: Decimal
    day: date
    old: bool
    rate: Rate | None  # empty: it was not converted
    day_change: Change
    month_change: Change
    year_change: Change


class Point(BaseModel):
    day: date
    value: float


class PricePage(BaseModel):
    reading: PriceReading | None  # empty: never tried
    rate_reading: PriceReading | None
    own_currency: Currency | None  # empty: there are no prices yet
    currency: Currency | None  # the one shown
    last: LastPrice | None  # empty with a currency: there is no rate to convert it with
    # The chart, oldest first. A long time without prices parts it into two lines.
    lines: list[list[Point]]
    cut: bool  # older prices are left out, because they cannot be compared with the newer ones


class RowPrice(BaseModel):
    """For the list, in the share's own currency."""

    value: Decimal
    currency: Currency
    day: date
    old: bool
    day_change: Change
    problem: PriceProblem | None


def price_page_of(
    session: Session,
    company: Company,
    currency: Currency | None,
    span: Span,
    today: date,
    settings: Settings,
) -> PricePage:
    series, dollar = series_of(session, company.ticker), series_of(session, DOLLAR)
    own: Currency | None = series.currency if series else None  # type: ignore[assignment]
    shown = (currency or own) if own else None
    prices = current(session, company.ticker)
    newest = prices[-1].day if prices else None
    gap = settings.price_gap_days
    rates: list[Dated] = []
    if shown != own:
        rates = current(session, DOLLAR)
        prices = converted(prices, rates, into_shekels=shown == "ILS", gap_days=gap)
    last = None
    lines: list[list[Point]] = []
    # The last price must be converted too, not one from before it.
    if prices and prices[-1].day == newest:
        day, value = prices[-1]
        rate = on_or_before(rates, day, gap)
        last = LastPrice(
            value=value,
            day=day,
            old=is_old(day, today, settings),
            rate=Rate(value=rate.value, day=rate.day) if rate else None,
            day_change=change(prices, day - timedelta(days=1), gap),
            month_change=change(prices, months_before(day, 1), gap),
            year_change=change(prices, months_before(day, 12), gap),
        )
        begin = months_before(day, MONTHS[span])
        base = on_or_before(prices, begin, gap)  # the chart starts where the change does
        lines = lines_of([one for one in prices if one.day >= (base.day if base else begin)], gap)
    return PricePage(
        reading=reading_of(series),
        rate_reading=reading_of(dollar),
        own_currency=own,
        currency=shown,
        last=last,
        lines=lines,
        cut=bool(series and series.cut),
    )


def row_price_of(
    session: Session, company: Company, today: date, settings: Settings
) -> RowPrice | None:
    series = series_of(session, company.ticker)
    newest = current(session, company.ticker, newest=2)
    if not series or not newest:
        return None
    day, value = newest[-1]
    return RowPrice(
        value=value,
        currency=series.currency,  # type: ignore[arg-type]  # checked by the database
        day=day,
        old=is_old(day, today, settings),
        day_change=change(newest, day - timedelta(days=1), settings.price_gap_days),
        problem=series.problem,  # type: ignore[arg-type]
    )


def reading_of(series: PriceSeries | None) -> PriceReading | None:
    return PriceReading.model_validate(series, from_attributes=True) if series else None


def is_old(day: date, today: date, settings: Settings) -> bool:
    return day < weekdays_before(today, settings.price_old_weekdays)


def change(prices: Sequence[Dated], target: date, gap: int) -> Change:
    base = on_or_before(prices, target, gap)
    part = growth(prices[-1].value, base.value) if base else None
    if base is None or part is None:
        return Change(value=None, since=None)
    return Change(value=float(part), since=base.day)


def lines_of(prices: Sequence[Dated], gap: int) -> list[list[Point]]:
    lines: list[list[Point]] = []
    for day, value in prices:
        if not lines or (day - lines[-1][-1].day).days > gap:
            lines.append([])
        lines[-1].append(Point(day=day, value=float(value)))
    return lines
