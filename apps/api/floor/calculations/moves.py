"""Did a price move more than it usually does? Pure."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from floor.calculations.figures import growth
from floor.calculations.prices import Dated, on_or_before

YEAR = 252  # closes in about a year


class Move(NamedTuple):
    since: Dated
    until: Dated
    change: Decimal  # a part: 0.1 is 10% more
    usual: Decimal  # so many of the moves before it, over as many closes, were no larger
    closes: int  # so many closes lie between the two

    @property
    def beyond(self) -> bool:
        return abs(self.change) > self.usual


def move_since(
    closes: Sequence[Dated], since: date, gap_days: int, part: Decimal, least: int
) -> Move | None:
    """From the last close up to `since` to the newest one, beside the moves over as many closes
    in the year before. None: no new close, or fewer than `least` such moves to compare with."""
    base = on_or_before(closes, since, gap_days)
    if base is None or closes[-1].day <= base.day:
        return None
    at = closes.index(base)
    length = len(closes) - 1 - at
    year = closes[max(at - YEAR - length + 1, 0) : at + 1]
    before = [
        abs(change)
        for old, new in zip(year, year[length:], strict=False)
        if (change := growth(new.value, old.value)) is not None
    ]
    change = growth(closes[-1].value, base.value)
    if change is None or len(before) < least:
        return None
    usual = sorted(before)[math.ceil(part * len(before)) - 1]
    return Move(base, closes[-1], change, usual, length)
