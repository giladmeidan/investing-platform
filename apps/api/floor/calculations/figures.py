"""Growth, margin and differences. A result that would mislead is None, never a number."""

from __future__ import annotations

from decimal import Decimal


def growth(now: Decimal, before: Decimal | None) -> Decimal | None:
    """The change as a part of the base: 0.1 is 10% more. Needs a base above zero."""
    if before is None or before <= 0:
        return None
    return (now - before) / before


def rest(whole: Decimal, part: Decimal) -> Decimal:
    """What is left of a whole without one part: a quarter of nine months, from the six before."""
    return whole - part


def margin(profit: Decimal, sales: Decimal | None) -> Decimal | None:
    """The part of sales that is left as profit. Needs sales above zero."""
    if sales is None or sales <= 0:
        return None
    return profit / sales
