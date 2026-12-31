"""How a share did since an idea was logged. Worked out by hand."""

from __future__ import annotations

import ast
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from floor.calculations.prices import Dated
from floor.calculations.record import Followed, first_below, follow, up_to
from floor.calculations.valuation import Split
from floor.core.settings import Settings
from floor.record.routes import cleaned, too_long
from tests.ways_to_a_model import imports

CLOSE = Decimal("0.005")
FLOOR = Path(__file__).parents[1] / "floor"


def at(day: int, value: str) -> Dated:
    return Dated(date(2026, 3, day), Decimal(value))


def split(day: int, times: str) -> Split:
    return Split(date(2026, 3, day), Decimal(times), True)


def followed(logged: Dated, closes: list[Dated], *splits: Split) -> Followed:
    found = follow(logged, logged.day, closes, splits, CLOSE)
    assert isinstance(found, Followed), found
    return found


@pytest.mark.parametrize(
    ("logged", "closes", "splits", "change"),
    [
        (at(2, "100"), [at(2, "100"), at(5, "115")], [], "0.15"),  # a rise
        (at(2, "80"), [at(2, "80"), at(5, "60")], [], "-0.25"),  # a fall
        # Ten for one: 100 then is 10 now, so 12 now was 120 then.
        (at(2, "100"), [at(2, "10"), at(5, "12")], [split(4, "10")], "0.2"),
        # One for four: 5 then is 20 now, so 18 now was 4.50 then.
        (at(2, "5"), [at(2, "20"), at(5, "18")], [split(4, "0.25")], "-0.1"),
        # A split on or before the logged day is in the logged price already.
        (at(4, "10"), [at(4, "10"), at(5, "12")], [split(4, "10")], "0.2"),
    ],
)
def test_the_change_since_it_was_logged(
    logged: Dated, closes: list[Dated], splits: list[Split], change: str
) -> None:
    found = followed(logged, closes, *splits)
    assert found.change(closes[-1].value) == Decimal(change)
    assert found.logged == logged


@pytest.mark.parametrize(
    ("closes", "splits", "why"),
    [
        ([], [], "no_prices"),
        ([at(3, "100")], [], "not_comparable"),  # the logged day is gone
        ([at(2, "10"), at(5, "12")], [], "not_comparable"),  # a split that nobody named
        # The source names the split before its prices show it.
        ([at(2, "100"), at(3, "101")], [split(4, "10")], "not_comparable"),
        ([at(2, "102"), at(3, "103")], [], "not_comparable"),  # the logged day was corrected
    ],
)
def test_prices_that_do_not_fit_the_logged_one_say_nothing(
    closes: list[Dated], splits: list[Split], why: str
) -> None:
    assert follow(at(2, "100"), date(2026, 3, 2), closes, splits, CLOSE) == why


def test_the_first_close_below_a_value() -> None:
    closes = [at(1, "70"), at(2, "100"), at(3, "80"), at(4, "79.99"), at(5, "60"), at(6, "90")]
    found = followed(at(2, "100"), closes)
    assert first_below(found, Decimal(80), date(2026, 3, 31)) == at(4, "79.99")
    assert first_below(found, Decimal(80), date(2026, 3, 4)) == at(4, "79.99")
    assert first_below(found, Decimal(80), date(2026, 3, 3)) is None  # too late
    # The close of the logged day itself never counts, nor one before it.
    assert first_below(found, Decimal(60), date(2026, 3, 31)) is None


def test_a_value_from_before_a_split_is_compared_in_the_shares_of_its_day() -> None:
    three = Split(date(2026, 3, 3), Decimal(1) / 3, True)  # one new share for three old ones
    found = followed(at(2, "30"), [at(2, "90"), at(4, "75"), at(5, "74.97")], three)
    # 75 now is 25 then, and no rounding of a third makes it less.
    assert first_below(found, Decimal(25), date(2026, 3, 31)) == at(5, "74.97")


def test_a_day_counts_as_known_once_something_newer_is_there() -> None:
    values = [at(2, "10"), at(5, "11")]
    assert up_to(values, date(2026, 3, 4), 14) == at(2, "10")
    assert up_to(values, date(2026, 3, 5), 14) == at(5, "11")
    assert up_to(values, date(2026, 3, 6), 14) is None
    assert up_to([], date(2026, 3, 6), 14) is None
    hole = [at(1, "9"), at(30, "11")]
    assert up_to(hole, date(2026, 3, 29), 14) is None
    assert up_to(hole, date(2026, 3, 29)) == at(1, "9")  # a share that was not traded


def test_a_split_on_the_day_of_the_idea_may_be_in_the_logged_price_already() -> None:
    """Read before that day's close: the last close is the day before, and divided already."""
    closes, ten = [at(2, "10"), at(4, "7")], [split(3, "10")]
    made = date(2026, 3, 3)
    after = follow(at(2, "10"), made, closes, ten, CLOSE)
    assert isinstance(after, Followed) and after.change(Decimal(7)) == Decimal("-0.3")
    before = follow(at(2, "100"), made, closes, ten, CLOSE)  # not divided yet
    assert isinstance(before, Followed) and before.change(Decimal(7)) == Decimal("-0.3")
    assert follow(at(2, "10"), date(2026, 3, 2), closes, ten, CLOSE) == "not_comparable"


def test_no_code_that_asks_a_model_can_reach_the_owners_words() -> None:
    asking = [*(FLOOR / "agents").rglob("*.py"), *(FLOOR / "llm").rglob("*.py")]
    assert len(asking) > 30
    for path in asking:
        module = ".".join(path.relative_to(FLOOR.parent).with_suffix("").parts)
        for origin, name in imports(ast.parse(path.read_text()), module):
            assert "floor.record" not in f"{origin}.{name}", module


def test_the_owners_words_are_cleaned_and_have_a_limit() -> None:
    assert cleaned(" a\x00b\u202e\r\nc\t ") == "ab\nc"
    settings = Settings(record_note_characters=3)
    assert too_long("abc", settings) is None
    assert too_long("abcd", settings) == "That is too long. It can have 3 characters."
