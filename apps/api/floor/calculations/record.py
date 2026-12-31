"""How a share did since an idea about it was logged. Pure.

A price of ours is adjusted for every split up to its reading, and the logged price is as it was on
its day. So each later price is brought back into the shares of that day, and the logged price is
never touched. The two readings of the logged day must then agree, or nothing is said.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from floor.calculations.figures import growth
from floor.calculations.prices import Dated, on_or_before
from floor.calculations.valuation import Split, product

CENT = Decimal("0.01")

# no_prices: none is stored. not_comparable: today's prices do not fit the logged one.
WhyNot = Literal["no_prices", "not_comparable"]


@dataclass(frozen=True)
class Followed:
    logged: Dated
    times: Decimal  # one share of the logged day is so many now
    closes: Sequence[Dated]  # as they are stored, oldest first

    @property
    def newest(self) -> date:
        return self.closes[-1].day

    def then(self, close: Decimal) -> Decimal:
        """A close in the shares of the logged day."""
        return close if self.times == 1 else (close * self.times).quantize(CENT)

    def change(self, close: Decimal) -> Decimal | None:
        """0.1 is 10% more than the logged price. Dividends are not in it."""
        return growth(close * self.times, self.logged.value)


def follow(
    logged: Dated, made_on: date, closes: Sequence[Dated], splits: Sequence[Split], close: Decimal
) -> Followed | WhyNot:
    """`made_on`: the day of the idea, on which its price had been read. A split between the two
    days may be in the logged price already, and the prices show whether it is.

    `close`: how far the two readings of the logged day may lie apart, as a part of it.

    They lie further apart when the source corrected that day, or when it names a split that its
    prices do not show yet.
    """
    if not closes:
        return "no_prices"
    base = next((one.value for one in closes if one.day == logged.day), None)
    if base is None:
        return "not_comparable"
    for day in (logged.day, max(logged.day, made_on)):
        times = product(splits, day)
        if abs(base * times / logged.value - 1) <= close:
            return Followed(logged, times, closes)
    return "not_comparable"


def first_below(followed: Followed, value: Decimal, by: date) -> Dated | None:
    """The first close after the logged one that was below a value in the shares of that day."""
    return next(
        (
            one
            for one in followed.closes
            if followed.logged.day < one.day <= by and followed.then(one.value) < value
        ),
        None,
    )


def up_to(values: Sequence[Dated], day: date, gap_days: int | None = None) -> Dated | None:
    """The value at the end of a day. None as long as nothing newer proves that it is known.

    Without `gap_days` it may be from long before: a share that was not traded for weeks has no
    other price."""
    if not values or values[-1].day < day:
        return None
    return on_or_before(values, day, (day - date.min).days if gap_days is None else gap_days)
