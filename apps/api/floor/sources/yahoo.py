"""Reads daily prices from Yahoo's chart address. Unofficial, for personal use; it may stop."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from floor.core.settings import Settings
from floor.sources.prices import Close, History, Index, PriceError, Prices
from floor.sources.web import Pace, Web, WebError
from floor.sources.yahoo_answers import history_of

CHART = "v8/finance/chart/{}?period1={}&period2={}&interval=1d&events=split"
INDEX: dict[Index, str] = {"S&P 500": "^GSPC", "TA-125": "^TA125.TA"}
DOLLAR = "ILS=X"  # shekels for one dollar
LONDON = ZoneInfo("Europe/London")  # where the days of a rate begin
# The usual form for a program that says its name. Yahoo refuses about half of the requests
# with a bare name (30 December 2026).
WHO = "Mozilla/5.0 (compatible; research-floor/1.0)"

type Clock = Callable[[], datetime]


def clock() -> datetime:
    return datetime.now(UTC)


class YahooPrices:
    source = "Yahoo"

    def __init__(self, settings: Settings, now: Clock = clock) -> None:
        self.settings = settings
        self.now = now
        self.web = Web(
            settings.prices_url,
            Pace(settings.prices_requests_per_second),
            settings.prices_timeout_seconds,
            settings.prices_max_bytes,
        )

    def share(self, ticker: str) -> History:
        return history_of(ticker, self.get(ticker), self.now(), self.settings)

    def dollar(self) -> History:
        return dollar_of(self.get(DOLLAR), self.now(), self.settings)

    def index(self, name: Index) -> History:
        symbol = INDEX[name]
        return history_of(symbol, self.get(symbol), self.now(), self.settings, traded=False)

    def get(self, symbol: str) -> bytes:
        try:
            now = self.now()
            begin = now - timedelta(days=self.settings.prices_days)
            path = CHART.format(
                quote(symbol, safe=""), int(begin.timestamp()), int(now.timestamp())
            )
            answer = self.web.get(path, WHO)
        except WebError as error:
            raise PriceError(error.problem, str(error)) from None
        if answer is None:
            raise PriceError("unknown_ticker", f"no share {symbol}")
        return answer


def dollar_of(answer: bytes, now: datetime, settings: Settings) -> History:
    history = history_of(DOLLAR, answer, now, settings, traded=False)
    if history.currency != "ILS":
        raise PriceError("odd", "the dollar is not in shekels")
    return replace(history, closes=rates_of(history.closes, now, settings))


def rates_of(closes: Sequence[Close], now: datetime, settings: Settings) -> tuple[Close, ...]:
    """Yahoo's day of an exchange rate ends up with the value at which it began, in London. That
    is the last one of the day before it, and is dated so here. While a day lasts, and for some
    time after, it holds a later value instead, so it waits."""

    def settled(day: date) -> bool:
        over = datetime.combine(day + timedelta(days=1), time(), LONDON)
        return now >= over + timedelta(hours=settings.rate_settles_hours)

    found = tuple(
        Close(before.day, close.value) for before, close in pairwise(closes) if settled(close.day)
    )
    if not found:
        raise PriceError("odd", "no dollar rate that can be dated")
    return found


class InventedPrices:
    """The fake: made-up prices up to yesterday, in Yahoo's shape, read by the same rules."""

    source = "invented prices"

    def __init__(self, settings: Settings, now: Clock = clock) -> None:
        self.settings = settings
        self.now = now

    def share(self, ticker: str) -> History:
        currency = "ILA" if ticker.endswith(".TA") else "USD"
        answer = invented(ticker, currency, 700.0 if currency == "ILA" else 100.0, self.now())
        return history_of(ticker, answer, self.now(), self.settings)

    def dollar(self) -> History:
        return dollar_of(invented(DOLLAR, "ILS", 3.5, self.now()), self.now(), self.settings)

    def index(self, name: Index) -> History:
        symbol = INDEX[name]
        currency = "USD" if name == "S&P 500" else "ILS"
        answer = invented(symbol, currency, 5000.0, self.now())
        return history_of(symbol, answer, self.now(), self.settings, traded=False)


def invented(symbol: str, currency: str, about: float, now: datetime) -> bytes:
    zone = ZoneInfo("Asia/Jerusalem" if currency == "ILA" else "America/New_York")
    today = now.astimezone(zone).date()
    days = [today - timedelta(days=back) for back in range(6 * 365, 0, -1)]
    days = [day for day in days if day.weekday() < 5]

    def at(day: date, hour: int) -> int:
        return int(datetime.combine(day, time(hour), zone).timestamp())

    def price(day: date) -> float | None:
        if currency == "ILA" and day.toordinal() % 11 == 0:
            return None  # days without a value are common in Tel Aviv
        return round(about * (1 + 0.3 * math.sin(day.toordinal() / 90)), 2)

    result: dict[str, Any] = {
        "meta": {
            "symbol": symbol,
            "currency": currency,
            "exchangeTimezoneName": zone.key,
            "longName": f"Invented {symbol}",
            "currentTradingPeriod": {"regular": {"start": at(today, 10), "end": at(today, 16)}},
        },
        "timestamp": [at(day, 10) for day in days],
        "indicators": {
            "quote": [{"close": [price(day) for day in days], "volume": [1] * len(days)}]
        },
    }
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


def prices(settings: Settings) -> Prices:
    return InventedPrices(settings) if settings.prices_invented else YahooPrices(settings)
