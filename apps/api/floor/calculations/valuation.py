"""How many years of profit a price is, and which splits lie between a report and today.

A price of ours is adjusted for every split up to its reading. The profit per share is what a
report said, in the shares of that report's day. So the profit is brought into today's shares,
and the price is never touched. A split counts only when its place is certain: the source's
list of splits also holds other things, such as a part of the company that was given away.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from itertools import pairwise
from typing import Literal, NamedTuple

HALF_A_CENT = Decimal("0.005")  # reports round a profit per share to cents
SLACK = Decimal("0.01")  # companies work an old figure out again after a split, or only divide it
JUMPS = (*map(Decimal, range(2, 101)), Decimal("1.5"))
CLEAR = Decimal("0.2")  # in smaller figures the rounding alone can look like a split


class Stated(NamedTuple):
    """One year's profit per share as reports gave it, from the first one with it to the last."""

    value: Decimal
    first: date
    until: date


class Split(NamedTuple):
    day: date
    times: Decimal  # new shares for one old
    plain: bool  # such as 10 for 1. Not 1281 for 1000, which is how a spin-off is written


def is_plain(new: Decimal, old: Decimal) -> bool:
    whole = new == new.to_integral_value() and old == old.to_integral_value()
    return whole and (max(new, old) <= 100 or 1 in (new, old))


def product(splits: Iterable[Split], after: date, to: date | None = None) -> Decimal:
    """What the splits after one day, and up to another, do together."""
    times = Decimal(1)
    for split in splits:
        if after < split.day and (to is None or split.day <= to):
            times *= split.times
    return times


def fits(old: Decimal, new: Decimal, times: Decimal) -> bool:
    """Whether the second is the first after such a split, as far as rounding lets us see."""
    rounding = HALF_A_CENT * (1 + 1 / times)
    return abs(old / times - new) <= rounding + SLACK * abs(new)


def is_moved(old: Decimal, new: Decimal, times: Decimal) -> bool:
    """The figure changed as a split of this size changes it, and no split would not fit."""
    return fits(old, new, times) and not fits(old, new, Decimal(1))


def unsure_days(
    years: Sequence[Sequence[Stated]], splits: Sequence[Split], apart_days: int
) -> list[date]:
    """The days of the splits whose place among the reports is not certain. Each year has its
    versions, oldest first.

    Certain is a split across which some year's figure moved by just that much. After the newest
    report nothing can show it. Then a plain split is certain, unless that report may have worked
    it in already.
    """
    pairs = [pair for versions in years for pair in pairwise(versions)]
    newest = max((one.until for versions in years for one in versions), default=None)
    if newest is None:
        return [split.day for split in splits]
    # A figure that jumped as after a split, with none in the list, or only a later one.
    jumps = [
        new.first
        for old, new in pairs
        if min(abs(old.value), abs(new.value)) >= CLEAR
        and not any(old.until < split.day <= new.first for split in splits)
        and any(is_moved(old.value, new.value, size) for n in JUMPS for size in (n, 1 / n))
    ]
    # Some figure stands in the newest report as in the one before it, so both count alike.
    steady = any(one.first < newest == one.until for versions in years for one in versions)
    unsure = set(jumps)
    for split in splits:
        shown = any(
            old.until < split.day <= new.first
            and is_moved(old.value, new.value, product(splits, old.until, new.first))
            for old, new in pairs
        )
        denied = any(
            one.first < split.day <= one.until and not fits(one.value, one.value, split.times)
            for versions in years
            for one in versions
        )
        if split.day > newest:
            shown = split.plain and (steady or (split.day - newest).days >= apart_days)
        if denied or not shown:
            unsure.add(split.day)
    return sorted(unsure)


Meaningless = Literal["loss", "near_zero", "too_few", "too_many"]


def years_of_profit(
    price: Decimal, stated: Decimal, today: Decimal, least: Decimal, few: Decimal, most: int
) -> Decimal | Meaningless:
    """The price divided by the profit per share. `stated` is the profit as its report rounded
    it, and `today` the same in today's shares."""
    if stated < 0:
        return "loss"
    if stated < least:
        return "near_zero"
    years = price / today
    if years < few:  # much more likely a wrong figure than so cheap a share
        return "too_few"
    return "too_many" if years > most else years
