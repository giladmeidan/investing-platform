"""Prices over time: which day counts, and one currency into the other."""

from __future__ import annotations

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple


class Dated(NamedTuple):
    day: date
    value: Decimal


def months_before(day: date, months: int) -> date:
    """The same day of an earlier month, or that month's last day."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def weekdays_before(day: date, count: int) -> date:
    """The day that many weekdays earlier. The day itself does not count."""
    while count:
        day -= timedelta(days=1)
        count -= day.weekday() < 5
    return day


def on_or_before(values: Sequence[Dated], day: date, gap_days: int) -> Dated | None:
    """The value of that day, or the nearest earlier one that is not too old for it."""
    place = bisect_right(values, day, key=lambda one: one.day)
    if place == 0 or (day - values[place - 1].day).days > gap_days:
        return None
    return values[place - 1]


def converted(
    values: Sequence[Dated], rates: Sequence[Dated], into_shekels: bool, gap_days: int
) -> list[Dated]:
    """Each day at its own rate: shekels for one dollar. A day without a rate is left out."""
    found = []
    for day, value in values:
        if rate := on_or_before(rates, day, gap_days):
            found.append(Dated(day, value * rate.value if into_shekels else value / rate.value))
    return found
