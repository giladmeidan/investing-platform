"""What would prove an idea wrong, in a form that code can check later. Pure.

A model names one of our measures, how far it would have to fall and by when. Code works out the
value from what is stored, and refuses a test that says nothing: one that is met already, that lies
far outside the company's own past, or that no report or price can answer in time.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from floor.agents.ideas.shapes import (
    Frame,
    Known,
    KnownValue,
    LoggedPrice,
    MadeTest,
    Measure,
    WrongIf,
)
from floor.agents.material import amount, percent

PARTS: tuple[Measure, ...] = ("sales_growth", "operating_margin")
AMOUNTS: tuple[Measure, ...] = (
    *("sales", "operating_profit", "net_profit", "operating_cash_flow"),
)
WORDS: dict[Measure, str] = {
    "closing_price": "closing price",
    "sales": "sales",
    "operating_profit": "operating profit",
    "net_profit": "net profit",
    "operating_cash_flow": "operating cash flow",
    "sales_growth": "sales growth",
    "operating_margin": "operating margin",
}
YEAR, QUARTER = timedelta(days=365), timedelta(days=91)
LEAST_POINTS = Decimal("0.01")
CENT, HUNDRED_THOUSAND, TENTH = Decimal("0.01"), Decimal(100_000), Decimal("0.001")


@dataclass(frozen=True)
class Rules:
    """From the settings."""

    short_days: int  # the end of a short time frame
    long_days: int
    least_days: int  # a test needs so much time at least
    least_fall: int  # percent, from the newest value. Less says nothing
    most_fall: int
    reach: Decimal  # so many times the width of its past a value may lie outside of it
    report_days: int  # a report comes so long after its period at the latest


def last_day(frame: Frame, today: date, rules: Rules) -> date:
    return today + timedelta(days=rules.short_days if frame == "short" else rules.long_days)


def day_of(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def made(
    one: WrongIf,
    known: Sequence[Known],
    frame: Frame,
    today: date,
    rules: Rules,
    event_on: date | None = None,
) -> MadeTest | str:
    """The test with its value, or what is wrong with it, in words for the analyst."""
    name = f"The test on the {WORDS[one.measure]}"
    past = next((k for k in known if (k.measure, k.span) == (one.measure, one.span)), None)
    if past is None:
        return f"{name} names something that the company does not report for a {one.span}."
    by, end = day_of(one.by), last_day(frame, today, rules)
    if by is None:
        return f"{name} has no day such as {end.isoformat()}."
    if not today + timedelta(days=rules.least_days) <= by <= end:
        return f"{name} ends on {by}, which is not inside the time frame that ends on {end}."
    if event_on and by < event_on:
        return f"{name} ends on {by}, before the event of {event_on}."
    if one.span != "day" and (due := next_report(past, rules)) > by:
        return f"{name} cannot be answered by {by}: the next such report may only come by {due}."
    newest = past.values[0]
    value = value_of(one, newest.value, rules)
    if isinstance(value, str):
        return f"{name} {value}"
    if newest.value <= value:
        return f"{name} is met already: it is below that value now."
    if one.measure in PARTS and newest.value - value < LEAST_POINTS:
        return f"{name} is less than one percentage point below the newest value."
    held = [each.value for each in past.values]
    if len(held) < 2:
        return f"{name} has no past to compare it with."
    if value < min(held) - rules.reach * (max(held) - min(held)):
        return f"{name} lies far below anything in the company's own past."
    return MadeTest(
        measure=one.measure,
        span=one.span,
        value=value,
        currency=past.currency,
        from_value=newest.value,
        from_label=newest.label,
        by=by,
    )


def value_of(one: WrongIf, newest: Decimal, rules: Rules) -> Decimal | str:
    said = Decimal(str(one.percent))
    if not said.is_finite() or abs(said) > 1000:
        return "has no usable percentage."
    if one.measure in PARTS:
        return (said / 100).quantize(TENTH)
    if not -rules.most_fall <= said <= -rules.least_fall:
        return f"must be a fall of {rules.least_fall}% to {rules.most_fall}% from the newest value."
    value = newest + abs(newest) * said / 100
    return value.quantize(CENT) if one.measure == "closing_price" else rounded(value)


def rounded(value: Decimal) -> Decimal:
    """To a tenth of a million, as amounts are shown. Small ones stay as they are."""
    if abs(value) < 10 * HUNDRED_THOUSAND:
        return value.quantize(Decimal(1))
    return (value / HUNDRED_THOUSAND).quantize(Decimal(1)) * HUNDRED_THOUSAND


def next_report(past: Known, rules: Rules) -> date:
    """By when the next report with this measure should be there, going by the last one."""
    newest = past.values[0]
    if past.span == "year":
        end = newest.end + YEAR
    else:  # nobody reports a fourth quarter by itself
        end = newest.end + (2 * QUARTER if newest.label.startswith("Q3") else QUARTER)
    took = (newest.filed_on - newest.end).days if newest.filed_on else rules.report_days
    return end + timedelta(days=min(max(took, 0), rules.report_days))


def shown_value(measure: Measure, value: Decimal, currency: str | None) -> str:
    if measure in PARTS or currency is None:
        return percent(float(value))
    return price(value, currency) if measure == "closing_price" else amount(value, currency)


def price(value: Decimal, currency: str) -> str:
    return f"{currency} {value:,.2f}"


def known_price(
    prices: Sequence[tuple[date, Decimal]], logged: LoggedPrice, first: date
) -> Known | None:
    """The closing price: the last one, and the lowest and highest since a day."""
    held = [(value, day) for day, value in prices if day >= first]
    if not held:
        return None
    ends = [(logged.value, logged.day), min(held), max(held)]
    return Known(
        measure="closing_price",
        span="day",
        currency=logged.currency,
        values=[KnownValue(label=str(d), end=d, value=v, filed_on=None) for v, d in ends],
    )


assert set(WORDS) == {"closing_price", *PARTS, *AMOUNTS}
