"""Worked out by hand."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from floor.calculations.prices import (
    Dated,
    converted,
    months_before,
    on_or_before,
    weekdays_before,
)


def at(day: int, value: str) -> Dated:
    return Dated(date(2026, 3, day), Decimal(value))


@pytest.mark.parametrize(
    ("day", "months", "before"),
    [
        (date(2026, 3, 31), 1, date(2026, 2, 28)),
        (date(2028, 2, 29), 12, date(2027, 2, 28)),
        (date(2026, 1, 15), 1, date(2025, 12, 15)),
        (date(2026, 12, 30), 12, date(2025, 12, 30)),
        (date(2026, 12, 30), 60, date(2021, 12, 30)),
    ],
)
def test_months_before(day: date, months: int, before: date) -> None:
    assert months_before(day, months) == before


@pytest.mark.parametrize(
    ("today", "before"),
    [
        (date(2026, 12, 30), date(2026, 12, 25)),  # Wednesday: Tuesday, Monday, Friday
        (date(2026, 12, 27), date(2026, 12, 23)),  # Sunday: Friday, Thursday, Wednesday
        (date(2026, 12, 25), date(2026, 12, 22)),
    ],
)
def test_the_last_three_weekdays(today: date, before: date) -> None:
    assert weekdays_before(today, 3) == before


def test_the_nearest_earlier_value() -> None:
    values = [at(2, "10"), at(5, "11")]
    assert on_or_before(values, date(2026, 3, 1), 14) is None
    assert on_or_before(values, date(2026, 3, 4), 14) == at(2, "10")
    assert on_or_before(values, date(2026, 3, 5), 14) == at(5, "11")
    assert on_or_before(values, date(2026, 3, 19), 14) == at(5, "11")
    assert on_or_before(values, date(2026, 3, 20), 14) is None


def test_each_day_is_converted_at_its_own_rate() -> None:
    rates = [at(2, "4"), at(4, "2.5")]
    prices = [at(1, "10"), at(2, "10"), at(3, "10"), at(4, "10")]  # no rate yet on the 1st
    assert converted(prices, rates, True, 14) == [at(2, "40"), at(3, "40"), at(4, "25")]
    assert converted(prices, rates, False, 14) == [at(2, "2.5"), at(3, "2.5"), at(4, "4")]
