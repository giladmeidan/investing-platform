"""Turns Yahoo's chart answer into daily prices. What cannot be trusted is refused or left out.

The source is unofficial and has no manual. Each rule here comes from 221 real answers read
on 30 December 2026 (docs/process/gotchas.md, "Data sources").
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from floor.core.settings import Settings
from floor.sources.prices import Close, Currency, History, PriceError

# What one unit of the answer is worth. ILA is an agora, a hundredth of a shekel.
UNITS: dict[str, tuple[Currency, int]] = {"USD": ("USD", 0), "ILS": ("ILS", 0), "ILA": ("ILS", -2)}


class Session(BaseModel):
    start: int
    end: int


class Sessions(BaseModel):
    regular: Session


class Meta(BaseModel):
    symbol: str
    currency: str | None = None
    exchangeTimezoneName: str
    longName: str | None = None
    shortName: str | None = None
    currentTradingPeriod: Sessions


class Quote(BaseModel):
    close: list[float | None] = []
    volume: list[float | None] = []


class Indicators(BaseModel):
    quote: list[Quote]


class Split(BaseModel):
    date: int
    numerator: float
    denominator: float


class Events(BaseModel):
    splits: dict[str, Split] = {}


class Result(BaseModel):
    meta: Meta
    timestamp: list[int] = []
    indicators: Indicators
    events: Events = Events()


class Chart(BaseModel):
    result: list[Result] | None


class Answer(BaseModel):
    chart: Chart


def history_of(
    symbol: str, answer: bytes, now: datetime, settings: Settings, traded: bool = True
) -> History:
    """`traded`: a day without sales that repeats the price before it was a closed market.
    Exchange rates have no sales."""
    try:
        results = Answer.model_validate_json(answer).chart.result
    except ValidationError as error:
        where = [".".join(map(str, one["loc"])) for one in error.errors()[:3]]
        raise PriceError("odd", f"{symbol}: not the shape we know, at {where}") from None
    if not results:
        raise PriceError("unknown_ticker", f"{symbol}: no result")
    result = results[0]
    meta = result.meta
    if meta.symbol != symbol:
        raise PriceError("odd", f"asked for {symbol}, got another symbol")
    if not result.timestamp:
        raise PriceError("unknown_ticker", f"{symbol}: no prices")
    if meta.currency not in UNITS:
        raise PriceError("odd", f"{symbol}: a currency we do not read")
    currency, power = UNITS[meta.currency]
    try:
        zone = ZoneInfo(meta.exchangeTimezoneName)
        closes = closes_of(result, zone, now, timedelta(minutes=settings.price_settles_minutes))
        splits = {
            datetime.fromtimestamp(one.date, zone).date(): one.numerator / one.denominator
            for one in result.events.splits.values()
        }
    except (ValueError, KeyError, OSError, ArithmeticError) as error:
        raise PriceError("odd", f"{symbol}: {type(error).__name__}") from None
    before = [None, *(close for _, close, _ in closes)]
    days = [
        (day, close)
        for (day, close, volume), last in zip(closes, before, strict=False)
        if not (traded and volume == 0 and last in (None, close))
    ]
    if not days:
        raise PriceError("unknown_ticker", f"{symbol}: no prices")

    start = last_break(days, splits, settings)
    if start and len(days) - start < settings.price_break_days:
        raise PriceError("odd", f"{symbol}: the prices changed their unit a few days ago")
    return History(
        name=meta.longName or meta.shortName or symbol,
        currency=currency,
        closes=tuple(
            # The source keeps about seven digits; what follows them is noise.
            Close(day, Decimal(f"{close:.7g}").scaleb(power))
            for day, close in days[start:]
        ),
        splits=tuple(sorted(splits.items())),
        cut=start > 0,
    )


def closes_of(
    result: Result, zone: ZoneInfo, now: datetime, settles: timedelta
) -> list[tuple[date, float, float | None]]:
    """Day, price and volume, oldest first. Days without a price are left out, and so is a day
    that is not over yet."""
    quote = result.indicators.quote[0] if result.indicators.quote else Quote()
    times, closes = result.timestamp, quote.close
    volumes = quote.volume or [None] * len(times)
    if not len(times) == len(closes) == len(volumes):
        raise ValueError("lists of different lengths")
    session = result.meta.currentTradingPeriod.regular
    open_day = (
        datetime.fromtimestamp(session.start, zone).date()
        if now < datetime.fromtimestamp(session.end, zone) + settles
        else None
    )
    found: dict[date, tuple[float, float | None]] = {}
    for time, close, volume in zip(times, closes, volumes, strict=True):
        day = datetime.fromtimestamp(time, zone).date()
        if close is None or not math.isfinite(close) or close <= 0:
            continue
        if open_day and day >= open_day:
            continue
        found[day] = (close, volume)
    return [(day, *found[day]) for day in sorted(found)]


def last_break(
    days: Sequence[tuple[date, float]], splits: dict[date, float], settings: Settings
) -> int:
    """Where the prices last changed their unit, or 0. Seen: older prices in shekels and newer
    ones in agorot, all marked as agorot. The other kind is a split that the source has not
    worked into its older prices yet."""
    found, times = 0, settings.price_break_times
    clear, close = math.log(settings.price_clear_split), math.log(settings.price_split_close)
    for place in range(1, len(days)):
        (before_day, before), (day, now) = days[place - 1], days[place]
        ratio = now / before
        if not 1 / times < ratio < times:
            found = place
        for split_day, factor in splits.items():
            if before_day < split_day <= day and factor > 0:
                size = abs(math.log(factor))
                left = abs(math.log(ratio * factor))  # nothing, if the split was not worked in
                if size >= clear and left < min(close, abs(math.log(ratio))):
                    found = place
    return found
