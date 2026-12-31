"""Worked out by hand."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from floor.calculations.valuation import (
    Split,
    Stated,
    is_plain,
    product,
    unsure_days,
    years_of_profit,
)

SPLIT_DAY = date(2024, 6, 10)
TEN = Split(SPLIT_DAY, Decimal(10), True)
SPIN_OFF = Split(SPLIT_DAY, Decimal("1.281"), False)


def said(value: str, first: int, until: int | None = None) -> Stated:
    """In the reports of February of these years."""
    return Stated(Decimal(value), date(first, 2, 20), date(until or first, 2, 20))


def unsure(*years: list[Stated], splits: tuple[Split, ...] = (TEN,)) -> list[date]:
    return unsure_days(years, splits, 90)


@pytest.mark.parametrize(
    ("price", "stated", "today", "result"),
    [
        ("150", "6", "6", Decimal(25)),
        ("84", "40", "4", Decimal(21)),  # after ten for one
        ("150", "-6", "-6", "loss"),
        ("150", "0", "0", "near_zero"),
        ("1", "0.04", "0.04", "near_zero"),
        ("20", "0.5", "0.05", "too_many"),
        ("10", "0.05", "0.05", Decimal(200)),
        ("150", "6000", "6000", "too_few"),  # a figure a thousand times too large
        ("1", "0.05", "0.005", Decimal(200)),  # what counts is how the report rounded it
    ],
)
def test_years_of_profit(price: str, stated: str, today: str, result: Decimal | str) -> None:
    found = years_of_profit(
        Decimal(price),
        Decimal(stated),
        Decimal(today),
        least=Decimal("0.05"),
        few=Decimal("0.5"),
        most=200,
    )
    assert found == result


def test_the_splits_between_two_days() -> None:
    two = Split(date(2025, 3, 3), Decimal("0.125"), True)
    assert product([TEN, two], date(2024, 1, 1)) == Decimal("1.25")
    assert product([TEN, two], date(2024, 1, 1), SPLIT_DAY) == 10
    assert product([TEN, two], SPLIT_DAY) == Decimal("0.125")  # that day's report has it


def test_a_split_is_certain_when_a_later_report_moved_a_year_by_it() -> None:
    assert unsure([said("12.96", 2024), said("1.30", 2025)], [said("2.94", 2025)]) == []
    # Seen: a company worked the year out again, and rounding is not all of the difference.
    three_for_two = Split(SPLIT_DAY, Decimal("1.5"), True)
    assert unsure([said("5.32", 2024), said("3.57", 2025)], splits=(three_for_two,)) == []
    # Eight old shares became one, in a year with a loss.
    one_for_eight = Split(SPLIT_DAY, Decimal("0.125"), True)
    assert unsure([said("-0.77", 2024), said("-6.16", 2025)], splits=(one_for_eight,)) == []


@pytest.mark.parametrize(
    "years",
    [
        [[said("12.96", 2023, 2025)]],  # the figure stayed the same
        [[said("12.96", 2024), said("11.80", 2025)]],  # it moved by something else
        [[said("12.96", 2024)], [said("2.94", 2025)]],  # no year is in both reports
        # One year says yes, another one no.
        [[said("12.96", 2024), said("1.30", 2025)], [said("9.00", 2023, 2025)]],
        [[said("0.02", 2024), said("0.01", 2025)]],  # rounding hides it
        [[]],
    ],
)
def test_without_that_a_split_is_not_certain(years: list[list[Stated]]) -> None:
    assert SPLIT_DAY in unsure(*years)


def test_a_spin_off_in_the_list_of_splits_is_not_certain() -> None:
    held = [said("5.07", 2023, 2025)]
    assert unsure(held, splits=(SPIN_OFF,)) == [SPLIT_DAY]
    assert unsure([said("5.07", 2023, 2024)], splits=(SPIN_OFF,)) == [SPLIT_DAY]
    # Together with a real split between the same two reports, nothing says which is which.
    later = Split(date(2024, 9, 2), Decimal(2), True)
    both = unsure([said("8.00", 2024), said("4.00", 2025)], splits=(SPIN_OFF, later))
    assert both == [SPLIT_DAY, later.day]


def test_after_the_newest_report_a_plain_split_is_certain_unless_it_may_be_in_there() -> None:
    assert unsure([said("12.96", 2024)]) == []  # 111 days after the only report
    soon = Split(date(2024, 3, 11), Decimal(10), True)
    assert unsure([said("12.96", 2024)], splits=(soon,)) == [soon.day]
    # A year that stands there as in the report before shows that it is not in there.
    assert unsure([said("9.10", 2023, 2024)], [said("12.96", 2024)], splits=(soon,)) == []
    # And a year that moved by it before its day shows that it is.
    moved = [said("91.00", 2023), said("9.10", 2024)]
    assert soon.day in unsure(moved, splits=(soon,))


def test_a_jump_like_a_split_that_no_split_explains() -> None:
    jumped = [said("8.00", 2023), said("2.00", 2024)]
    assert unsure(jumped, splits=()) == [date(2024, 2, 20)]
    assert unsure([said("8.00", 2023), said("7.10", 2024)], splits=()) == []  # a correction


@pytest.mark.parametrize(
    ("new", "old", "plain"),
    [
        ("10", "1", True),
        ("3", "2", True),
        ("1", "150", True),
        ("1281", "1000", False),
        ("1.281", "1", False),
    ],
)
def test_which_splits_look_like_one(new: str, old: str, plain: bool) -> None:
    assert is_plain(Decimal(new), Decimal(old)) == plain
