from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from floor.calculations.moves import Move, move_since
from floor.calculations.prices import Dated

BEGIN = date(2026, 1, 1)
PART = Decimal("0.95")


def closes(*values: str) -> list[Dated]:
    return [Dated(BEGIN + timedelta(days=at), Decimal(one)) for at, one in enumerate(values)]


def since(prices: list[Dated], back: int, least: int = 3) -> Move | None:
    return move_since(prices, prices[-1 - back].day, 14, PART, least)


def test_a_move_beside_the_moves_before_it() -> None:
    # Moves of a day: 1%, 1%, then 10% down.
    steady = closes("100", "101", "100", "101", "100", "90")
    move = since(steady, back=1)
    assert move and (move.change, move.closes, move.beyond) == (Decimal("-0.1"), 1, True)
    assert move.usual == Decimal("0.01")
    # The same fall, where such days are common.
    wild = closes("100", "90", "100", "90", "100", "90")
    move = since(wild, back=1)
    assert move and not move.beyond


def test_a_longer_time_is_compared_with_moves_as_long() -> None:
    # 1 more each day: each two days 2, and nothing unusual about that.
    rising = closes(*(str(100 + at) for at in range(12)))
    move = since(rising, back=2)
    assert move and move.closes == 2 and not move.beyond
    assert Decimal("0.019") < move.usual < Decimal("0.0201")


def test_the_move_itself_is_not_among_the_usual_ones() -> None:
    prices = closes("100", "100", "100", "100", "100", "50")
    move = since(prices, back=1, least=4)
    assert move and move.usual == 0 and move.beyond
    assert since(prices, back=1, least=5) is None  # too few to compare with


def test_only_a_year_before_counts() -> None:
    old = ["100", "200", "100"] + ["100"] * 253 + ["101"]
    move = since(closes(*old), back=1)
    assert move and move.usual == 0 and move.beyond


def test_without_a_new_close_or_a_known_one_there_is_no_move() -> None:
    prices = closes("100", "101", "100", "101", "100")
    assert move_since(prices, prices[-1].day, 14, PART, 1) is None
    assert move_since(prices, BEGIN - timedelta(days=1), 14, PART, 1) is None
    assert move_since([], BEGIN, 14, PART, 1) is None
