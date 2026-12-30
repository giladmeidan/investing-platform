"""Worked out by hand."""

from decimal import Decimal

import pytest

from floor.calculations.figures import growth, margin


@pytest.mark.parametrize(
    ("now", "before", "result"),
    [
        (110, 100, "0.1"),
        (90, 120, "-0.25"),
        (0, 50, "-1"),
        (-30, 60, "-1.5"),
        (10, 0, None),
        (10, -5, None),
        (-10, -5, None),
        (10, None, None),
    ],
)
def test_growth(now: int, before: int | None, result: str | None) -> None:
    base = None if before is None else Decimal(before)
    assert growth(Decimal(now), base) == (None if result is None else Decimal(result))


@pytest.mark.parametrize(
    ("profit", "sales", "result"),
    [(30, 120, "0.25"), (-6, 24, "-0.25"), (0, 5, "0"), (5, 0, None), (5, -1, None)],
)
def test_margin(profit: int, sales: int, result: str | None) -> None:
    assert margin(Decimal(profit), Decimal(sales)) == (None if result is None else Decimal(result))


def test_margin_without_sales() -> None:
    assert margin(Decimal(5), None) is None
