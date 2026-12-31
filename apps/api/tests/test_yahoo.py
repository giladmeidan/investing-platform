"""Reading Yahoo's answer. Every price here is invented, in the shape of the real answer."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from floor.core.settings import Settings
from floor.sources.prices import INDEXES, Close, History, PriceError, Split
from floor.sources.yahoo import InventedPrices, YahooPrices, rates_of
from floor.sources.yahoo_answers import history_of

NEW_YORK = ZoneInfo("America/New_York")
MONDAY = date(2026, 3, 2)
LATER = datetime(2026, 12, 1, tzinfo=UTC)


def answer(
    *closes: float | None,
    currency: str | None = "USD",
    volumes: list[int | None] | None = None,
    splits: dict[int, tuple[int, int]] | None = None,
    session: date = date(2026, 12, 1),
    **meta: Any,
) -> bytes:
    """One price per weekday from Monday 2 March 2026. `splits`: which of them, and new per old."""
    days = [MONDAY + timedelta(days=7 * (n // 5) + n % 5) for n in range(len(closes))]

    def at(day: date, hour: int, minute: int = 0) -> int:
        return int(datetime.combine(day, time(hour, minute), NEW_YORK).timestamp())

    result = {
        "meta": {
            "symbol": "XYZ",
            "currency": currency,
            "exchangeTimezoneName": "America/New_York",
            "longName": "Example",
            "currentTradingPeriod": {
                "regular": {"start": at(session, 9, 30), "end": at(session, 16)}
            },
            **meta,
        },
        "timestamp": [at(day, 9, 30) for day in days],
        "indicators": {"quote": [{"close": closes, "volume": volumes or [9] * len(closes)}]},
        "events": {
            "splits": {
                str(n): {"date": at(days[n], 9, 30), "numerator": new, "denominator": old}
                for n, (new, old) in (splits or {}).items()
            }
        },
    }
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


def read(body: bytes, now: datetime = LATER) -> History:
    return history_of("XYZ", body, now, Settings())


def values(history: History) -> list[str]:
    return [f"{close.value:f}" for close in history.closes]


def problem_of(body: bytes) -> str:
    with pytest.raises(PriceError) as caught:
        read(body)
    return caught.value.problem


@pytest.mark.parametrize(
    ("currency", "shown", "value"),
    [("ILA", "ILS", "7.311"), ("ILS", "ILS", "731.1"), ("USD", "USD", "731.1")],
)
def test_the_unit_comes_from_the_answer(currency: str, shown: str, value: str) -> None:
    history = read(answer(731.0999755859375, currency=currency))
    assert (history.currency, values(history)) == (shown, [value])


@pytest.mark.parametrize("currency", ["GBp", "EUR", None])
def test_another_currency_is_not_guessed(currency: str | None) -> None:
    assert problem_of(answer(10, currency=currency)) == "odd"


def test_days_without_a_price_are_left_out() -> None:
    # None: no value. 0: not a price. The fifth repeats the day before on a closed market.
    history = read(answer(10, None, 0, 11, 11, 12, volumes=[5, None, 5, 5, 0, None]))
    assert [(close.day.day, close.value) for close in history.closes] == [
        (2, Decimal(10)),
        (5, Decimal(11)),
        (9, Decimal(12)),
    ]
    # Seen on three days in Tel Aviv: no sales in the answer, but a new price.
    assert values(read(answer(10, 11, 11, volumes=[5, 0, 0]))) == ["10", "11"]


@pytest.mark.parametrize(
    ("hour", "minute", "days"), [(9, 0, 1), (15, 0, 1), (16, 29, 1), (16, 31, 2), (23, 0, 2)]
)
def test_a_day_counts_once_its_market_has_closed(hour: int, minute: int, days: int) -> None:
    now = datetime(2026, 3, 3, hour, minute, tzinfo=NEW_YORK)
    assert len(read(answer(10, 11, session=date(2026, 3, 3)), now).closes) == days


def test_a_summer_midnight_in_london_is_its_own_day() -> None:
    body = json.loads(answer(3.5))
    result = body["chart"]["result"][0]
    result["meta"]["exchangeTimezoneName"] = "Europe/London"
    result["timestamp"] = [int(datetime(2026, 7, 5, 23, 0, tzinfo=UTC).timestamp())]
    assert read(json.dumps(body).encode()).closes[0].day == date(2026, 7, 6)


def test_a_split_that_is_worked_in_stays_whole() -> None:
    history = read(answer(10, 10.2, 10.1, 10.3, splits={2: (10, 1)}))
    assert (len(history.closes), history.cut) == (4, False)
    assert history.splits == (Split(date(2026, 3, 4), Decimal(10), Decimal(1)),)


@pytest.mark.parametrize(("split", "fall"), [((3, 2), 0.81), ((2, 1), 0.7)])
def test_a_bad_day_is_not_taken_for_a_split(split: tuple[int, int], fall: float) -> None:
    assert not read(answer(10, 10, 10 * fall, splits={2: split})).cut


@pytest.mark.parametrize(
    ("split", "old", "new"), [((10, 1), 100, 10.1), ((1, 5), 2, 9.7), ((2, 1), 40, 21)]
)
def test_a_split_that_is_not_worked_in_is_never_a_crash(
    split: tuple[int, int], old: float, new: float
) -> None:
    assert problem_of(answer(old, old, *[new] * 4, splits={2: split})) == "odd"
    history = read(answer(old, old, *[new] * 5, splits={2: split}))
    assert (set(values(history)), history.cut) == ({str(new)}, True)


def test_shekels_marked_as_agorot_are_left_out() -> None:
    """Seen on four Tel Aviv shares: older prices in shekels, newer in agorot, all marked ILA."""
    assert problem_of(answer(2.3, 2.2, 222, 228, 231, 230, currency="ILA")) == "odd"
    history = read(answer(2.3, 2.2, 222, 228, 231, 230, 229, currency="ILA"))
    assert (values(history), history.cut) == (["2.22", "2.28", "2.31", "2.30", "2.29"], True)


def test_a_short_slip_into_another_unit_without_sales_is_left_out() -> None:
    """Seen on three thin Tel Aviv shares: a few days at a hundredth, then back."""
    closes, volumes = (700, 710, 7.1, 7.1, 710, 720), [5, 5, 0, 0, 0, 5]
    history = read(answer(*closes, currency="ILA", volumes=[*volumes]))
    assert (values(history), history.cut) == (["7.00", "7.10", "7.20"], False)


@pytest.mark.parametrize(
    ("day", "hour", "rates"),
    [
        (30, 17, {24: "3.2979"}),  # the 29th has been over for 17 hours
        (30, 18, {24: "3.2979", 28: "3.3168"}),
        (31, 17, {24: "3.2979", 28: "3.3168"}),
        (31, 18, {24: "3.2979", 28: "3.3168", 29: "3.3340"}),
    ],
)
def test_a_rate_belongs_to_the_day_before_it_in_the_answer(
    day: int, hour: int, rates: dict[int, str]
) -> None:
    """Yahoo's day begins with its value, so that is how the day before ended. The 25th has none."""
    answered = {24: "3.3075", 28: "3.2979", 29: "3.3168", 30: "3.3340"}
    closes = [Close(date(2026, 12, n), Decimal(value)) for n, value in answered.items()]
    found = rates_of(closes, datetime(2026, 12, day, hour, tzinfo=UTC), Settings())
    assert {close.day.day: str(close.value) for close in found} == rates


def test_no_rate_that_can_be_dated_is_a_problem() -> None:
    with pytest.raises(PriceError, match="odd"):
        rates_of([Close(MONDAY, Decimal(3))], LATER, Settings())


def test_a_real_jump_is_kept() -> None:
    history = read(answer(63, 174, 133))
    assert (len(history.closes), history.cut) == (3, False)


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (b"", "odd"),
        (b"<html>Busy</html>", "odd"),
        (b'{"chart": {}}', "odd"),
        (b'{"chart": {"result": null, "error": {"code": "Not Found"}}}', "unknown_ticker"),
        (answer(), "unknown_ticker"),
        (answer(None, None), "unknown_ticker"),
        (answer(10, symbol="ABC"), "odd"),
        (answer(10, exchangeTimezoneName="Nowhere"), "odd"),
        (answer(10, 11, volumes=[1]), "odd"),
        (answer(10, 11, splits={1: (1, 0)}), "odd"),
    ],
)
def test_odd_answers(body: bytes, problem: str) -> None:
    assert problem_of(body) == problem


def test_nobody_there_and_the_name_in_the_address() -> None:
    source = YahooPrices(Settings(prices_url="http://127.0.0.1:1"))
    with pytest.raises(PriceError, match="unreachable: v8/finance/chart/A%2F%3FB"):
        source.share("A/?B")


def test_six_years_are_asked_for_and_an_index_has_its_own_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = []

    def get(path: str, who: str) -> bytes:
        asked.append(path)
        return answer(5000, 5010, symbol="^GSPC", volumes=[0, 0])

    source = YahooPrices(Settings(), lambda: LATER)
    monkeypatch.setattr(source.web, "get", get)
    assert values(source.index("S&P 500")) == ["5000", "5010"]
    begin, end = (int(number) for number in re.findall(r"period.=(\d+)", asked[0]))
    assert asked[0].startswith("v8/finance/chart/%5EGSPC?")
    assert (end, (end - begin) / 86400) == (LATER.timestamp(), 2200)


def test_the_invented_prices_hold_for_both_markets() -> None:
    source = InventedPrices(Settings())
    assert all(len(source.index(name).closes) > 1000 for name in INDEXES)
    share, dollar = source.share("BEZQ.TA"), source.dollar()
    assert (share.currency, share.cut, dollar.currency) == ("ILS", False, "ILS")
    assert 4 < share.closes[-1].value < 10
    assert len(share.closes) > 1000
