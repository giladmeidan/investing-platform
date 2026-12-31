"""How many years of profit a share's price is, today and at the end of its last five years.

Everything is worked out from what is stored, by `calculations/valuation.py`. When one part is
missing or not certain there is no number, and `why` says which part.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.calculations.prices import Dated, on_or_before
from floor.calculations.valuation import (
    Meaningless,
    Split,
    Stated,
    fits,
    is_plain,
    product,
    unsure_days,
    years_of_profit,
)
from floor.companies.models import Company, Figure, Report, ReportCover, ReportReading
from floor.companies.page import ReportLink, Value, with_gaps
from floor.companies.page import rows_of as periods_of
from floor.companies.price_page import Rate, is_old
from floor.companies.price_reading import DOLLAR, current, series_of, splits_of
from floor.core.settings import Settings
from floor.sources.company_reports import Security
from floor.sources.prices import Currency
from floor.sources.report_cover import kinds_of, share_of

# Why there is no number at all.
WhyNone = Literal[
    "no_figures",  # no profit per share is stored
    "unsupported",  # the reports use accounting names that the app cannot read
    "no_prices",
    "read_again",  # the prices are from before the app stored splits
    "no_cover",  # the first page of no report was read yet
    "several",  # one share stands for several of the company's own, or for a part of one
    "unknown_share",  # the report does not name this share, or not clearly
    "two_kinds",  # there are several kinds of shares, and the profit may be of another one
    "currency",  # the profit is in one that the app has no rate for
]
# Why one of them has none.
Why = Literal[Meaningless, "no_profit", "old_profit", "no_price", "no_rate", "split"]


class SplitDay(BaseModel):
    day: date
    new: Decimal
    old: Decimal


class ProfitPerShare(BaseModel):
    value: Decimal  # as the report gives it
    currency: Currency
    report: ReportLink
    corrected: bool  # an earlier report gave another value, and not because of a split
    splits: list[SplitDay]  # since then, and worked in here
    today: Decimal  # in today's shares


class PriceThen(BaseModel):
    value: Decimal  # adjusted for later splits, like every price of ours
    currency: Currency
    day: date
    old: bool
    rate: Rate | None  # empty: price and profit are in one currency


class YearsOfProfit(BaseModel):
    """The price of one day divided by the profit per share of one financial year."""

    label: str  # of the year
    year_end: date | None  # empty: nothing is known about this year
    price: PriceThen | None
    profit: ProfitPerShare | None
    years: float | None
    why: Why | None  # empty: there is a number


class ValuationPage(BaseModel):
    why: WhyNone | None  # empty: `today` and `past` are there
    today: YearsOfProfit | None
    past: list[YearsOfProfit]  # each at the end of its own year, newest first
    lowest: float | None  # of `past`; empty when fewer than two have a number
    highest: float | None
    unsure: list[date]  # splits, or jumps like one, that cannot be placed among the reports


@dataclass
class Material:
    prices: list[Dated]
    price_currency: Currency
    rates: list[Dated]
    splits: list[Split]
    split_days: list[SplitDay]
    unsure: list[date]
    versions: dict[date, list[Stated]]  # of the profit per share, by the end of the year


def nothing(why: WhyNone) -> ValuationPage:
    return ValuationPage(why=why, today=None, past=[], lowest=None, highest=None, unsure=[])


def valuation_page_of(
    session: Session, company: Company, today: date, settings: Settings
) -> ValuationPage:
    reading = session.get(ReportReading, company.id)
    if reading and reading.sec_id == company.sec_id and reading.coverage == "unsupported":
        return nothing("unsupported")
    figures = list(
        session.scalars(
            select(Figure)
            .join(Figure.report)
            .where(
                Figure.company_id == company.id,
                Report.sec_id == company.sec_id,
                Figure.span == "year",
            )
        )
    )
    years = with_gaps(periods_of(figures, "year"))[: settings.years_shown]
    profits = [values["profit_per_share"] for _, _, _, values in years if PER_SHARE in values]
    if not profits:
        return nothing("no_figures")
    series = series_of(session, company.ticker)
    prices = current(session, company.ticker)
    if series is None or not prices:
        return nothing("no_prices")
    known = splits_of(session, company.ticker)
    if known is None:
        return nothing("read_again")
    if {profit.currency for profit in profits} - {"USD", "ILS"}:
        return nothing("currency")

    splits = [Split(one.day, one.new / one.old, is_plain(one.new, one.old)) for one in known]
    versions = versions_of(figures)
    material = Material(
        prices=prices,
        price_currency=series.currency,  # type: ignore[arg-type]  # checked by the database
        rates=current(session, DOLLAR),
        splits=splits,
        split_days=[SplitDay(day=one.day, new=one.new, old=one.old) for one in known],
        unsure=unsure_days(list(versions.values()), splits, settings.split_apart_days),
        versions=versions,
    )
    # On the morning of a split the source may name it before its prices show it.
    material.unsure += [
        one.day for one in splits if one.day > prices[-1].day and one.day not in material.unsure
    ]
    if why := why_not_this_share(session, company, years[0][3], material, settings):
        return nothing(why)

    past = [
        divided(material, label, end if start else None, values, end, today, settings)
        for start, end, label, values in years
    ]
    _, end, label, values = years[0]
    now = divided(material, label, end, values, prices[-1].day, today, settings)
    if now.price and (now.price.day - end).days > settings.profit_old_days:
        now.years, now.why = None, "old_profit"
    if now.price and now.price.day < end:
        now.years, now.why = None, "no_price"
    numbers = [one.years for one in past if one.years is not None]
    enough = len(numbers) > 1
    oldest = min(one.year_end for one in past if one.year_end)
    return ValuationPage(
        why=None,
        today=now,
        past=past,
        lowest=min(numbers) if enough else None,
        highest=max(numbers) if enough else None,
        unsure=[day for day in material.unsure if day > oldest],
    )


PER_SHARE = "profit_per_share"


def versions_of(figures: Sequence[Figure]) -> dict[date, list[Stated]]:
    """What the reports gave for each year, oldest first, in the currency they use now."""
    mine = [figure for figure in figures if figure.measure == PER_SHARE]
    newest = max((one for one in mine if not one.replaced_at), key=lambda one: one.period_end)
    found: dict[date, list[Stated]] = defaultdict(list)
    for figure in sorted(mine, key=lambda one: (one.report.filed_on, one.stated_until)):
        if figure.currency == newest.currency:
            stated = Stated(figure.value, figure.report.filed_on, figure.stated_until)
            found[figure.period_end].append(stated)
    return found


def why_not_this_share(
    session: Session,
    company: Company,
    newest: dict[str, Value],
    material: Material,
    settings: Settings,
) -> WhyNone | None:
    """Is the profit per share that of the share with this price? By the newest first page."""
    cover = session.scalars(
        select(ReportCover)
        .join(ReportCover.report)
        .where(Report.company_id == company.id, Report.sec_id == company.sec_id)
        .order_by(Report.filed_on.desc(), Report.number.desc())
        .limit(1)
    ).first()
    if cover is None:
        return "no_cover"
    securities = tuple(Security(one.symbol, one.title) for one in cover.securities)
    stands = share_of(company.ticker, securities, cover.depositary)
    if stands != "one":
        return "several" if stands == "several" else "unknown_share"
    if kinds_of(securities) < 2:
        return None
    # The profit behind the figure, divided by it, is a number of shares. If all kinds together
    # are about so many, each has the same part of the profit.
    profit, per_share = newest.get("net_profit"), newest.get(PER_SHARE)
    if not profit or not per_share or not per_share.value or not cover.shares:
        return "two_kinds"
    since = product(material.splits, per_share.stated_until, cover.report.filed_on)
    behind = profit.value / per_share.value * since
    return None if abs(behind / cover.shares - 1) <= settings.shares_close else "two_kinds"


def divided(
    material: Material,
    label: str,
    year_end: date | None,
    values: dict[str, Value],
    day: date,
    today: date,
    settings: Settings,
) -> YearsOfProfit:
    row = YearsOfProfit(
        label=label, year_end=year_end, price=None, profit=None, years=None, why=None
    )
    value = values.get(PER_SHARE)
    price = on_or_before(material.prices, day, settings.price_gap_days)
    if price:
        row.price = PriceThen(
            value=price.value,
            currency=material.price_currency,
            day=price.day,
            old=day == material.prices[-1].day and is_old(day, today, settings),
            rate=None,
        )
    if value is None or year_end is None:
        row.why = "no_profit"
        return row
    after = [one for one in material.split_days if one.day > value.stated_until]
    each = value.value / product(material.splits, value.stated_until)
    # A price from before a split has it worked in, whatever the split really was. So each one
    # since the end of the year must be certain, not only those since the report.
    begin = min(price.day, year_end) if price else year_end
    is_unsure = any(one > begin for one in material.unsure)
    row.profit = ProfitPerShare(
        value=value.value,
        currency=value.currency,  # type: ignore[arg-type]  # looked at in `valuation_page_of`
        report=value.report,
        corrected=is_corrected(material, year_end),
        splits=[] if is_unsure else after,
        today=value.value if is_unsure else each,
    )
    if is_unsure:
        row.why = "split"
        return row
    if row.price is None or price is None:
        row.why = "no_price"
        return row
    amount = price.value
    if value.currency != material.price_currency:
        rate = on_or_before(material.rates, price.day, settings.price_gap_days)
        if rate is None:
            row.why = "no_rate"
            return row
        row.price.rate = Rate(value=rate.value, day=rate.day)
        into_shekels = value.currency == "ILS"
        amount = amount * rate.value if into_shekels else amount / rate.value
    result = years_of_profit(
        amount,
        value.value,
        each,
        settings.profit_least,
        settings.profit_least_years,
        settings.profit_most_years,
    )
    if isinstance(result, Decimal):
        row.years = float(result)
    else:
        row.why = result
    return row


def is_corrected(material: Material, year_end: date) -> bool:
    versions = material.versions.get(year_end, [])
    return any(
        not fits(old.value, new.value, product(material.splits, old.until, new.first))
        for old, new in zip(versions, versions[1:], strict=False)
    )
