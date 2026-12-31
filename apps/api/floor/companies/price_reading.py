"""Reads prices and stores them: all of a reading, or nothing of it."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.calculations.prices import Dated, months_before
from floor.companies.models import Price, PriceSeries, PriceSplit
from floor.core.settings import Settings
from floor.sources.prices import History, Index, PriceError, PriceProblem, Prices, Split

log = logging.getLogger("floor.prices")

DOLLAR = "USD/ILS"  # the symbol under which the shekels for one dollar are stored
INDEX: dict[Index, str] = {"S&P 500": "INDEX/SP500", "TA-125": "INDEX/TA125"}
MONTHS_READ = 60  # at least so many, which every source gives


class Doubt(PriceError):
    """The answer is whole, but does not fit the prices we have."""

    def __init__(self, why: str, history: History) -> None:
        super().__init__("odd", why)
        self.why = why
        self.last = history.closes[-1]
        self.values = {close.day: close.value for close in history.closes}


def refresh(
    session: Session, symbol: str, source: str, read: Callable[[], History], settings: Settings
) -> PriceProblem | None:
    """None when it worked. After a problem the prices are the ones from before."""
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: PriceProblem
    doubt: Doubt | None = None
    try:
        history = read()
        with session.begin():
            save(session, symbol, source, history, settings)
        return None
    except PriceError as error:
        problem, why, doubt = error.problem, str(error), error if isinstance(error, Doubt) else None
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        problem, why = "odd", f"the database refused it: {type(error).__name__}"
    log.warning("reading prices failed", extra={"fields": {"symbol": symbol, "why": why}})
    with session.begin():
        series = locked(session, symbol)
        series.tried_at = datetime.now(UTC)
        series.problem = problem
        if doubt and not same_answer(series, doubt, settings):
            series.doubted_since, series.doubt = series.tried_at, doubt.why
            series.doubted_day, series.doubted_value = doubt.last.day, doubt.last.value
    return problem


def locked(session: Session, symbol: str) -> PriceSeries:
    """The series, made if it is new. Two readings of one are stored one after the other."""
    session.execute(insert(PriceSeries).values(symbol=symbol, cut=False).on_conflict_do_nothing())
    return session.scalars(
        select(PriceSeries).where(PriceSeries.symbol == symbol).with_for_update()
    ).one()


def series_of(session: Session, symbol: str) -> PriceSeries | None:
    return session.scalars(select(PriceSeries).where(PriceSeries.symbol == symbol)).one_or_none()


def current(session: Session, symbol: str, newest: int | None = None) -> list[Dated]:
    """The prices of the last good reading, oldest first. `newest`: only so many.

    One query finds the reading and its prices: a refresh may finish at any moment.
    """
    rows = session.execute(
        select(Price.day, Price.value)
        .join(PriceSeries, PriceSeries.id == Price.series_id)
        .where(PriceSeries.symbol == symbol, Price.read_at == PriceSeries.read_at)
        .order_by(Price.day.desc())
        .limit(newest)
    )
    return [Dated(day, value) for day, value in rows][::-1]


def splits_of(session: Session, symbol: str) -> list[Split] | None:
    """The splits of the last good reading, oldest first. None: that one did not store them."""
    series = series_of(session, symbol)
    if series is None or series.read_at is None or series.splits_read_at != series.read_at:
        return None
    rows = session.scalars(
        select(PriceSplit)
        .where(PriceSplit.series_id == series.id, PriceSplit.read_at == series.read_at)
        .order_by(PriceSplit.day)
    )
    return [Split(row.day, row.new_shares, row.old_shares) for row in rows]


def refresh_indexes(session: Session, source: Prices, settings: Settings) -> PriceProblem | None:
    """Both, also when the first one fails. The problem is that of the last one that did."""
    problem: PriceProblem | None = None
    for name, symbol in INDEX.items():
        read = partial(source.index, name)
        problem = refresh(session, symbol, source.source, read, settings) or problem
    return problem


def save(session: Session, symbol: str, source: str, history: History, settings: Settings) -> None:
    series = locked(session, symbol)
    now = datetime.now(UTC)
    if series.source == source:  # another source is a new start
        try:
            if series.currency != history.currency:
                raise Doubt("the currency changed", history)
            refuse_a_step_back(current(session, symbol), history, settings)
        except Doubt as doubt:
            if not believed(series, doubt, now, settings):
                raise
    new = insert(Price).values(
        [
            {
                "series_id": series.id,
                "day": close.day,
                "value": close.value,
                "currency": history.currency,
                "source": source,
                "read_at": now,
            }
            for close in history.closes
        ]
    )
    session.execute(
        new.on_conflict_do_update(
            index_elements=["series_id", "day"],
            set_={name: new.excluded[name] for name in ("value", "currency", "source", "read_at")},
        )
    )
    if history.splits:
        rows = insert(PriceSplit).values(
            [
                {
                    "series_id": series.id,
                    "day": split.day,
                    "new_shares": split.new,
                    "old_shares": split.old,
                    "read_at": now,
                }
                for split in history.splits
            ]
        )
        session.execute(
            rows.on_conflict_do_update(
                index_elements=["series_id", "day"],
                set_={
                    name: rows.excluded[name] for name in ("new_shares", "old_shares", "read_at")
                },
            )
        )
    series.splits_read_at = now
    series.source = source
    series.name = history.name
    series.currency = history.currency
    series.cut = history.cut
    series.read_at = series.tried_at = now
    series.problem = series.doubted_since = series.doubt = None
    series.doubted_day = series.doubted_value = None


def same_answer(series: PriceSeries, doubt: Doubt, settings: Settings) -> bool:
    """Is this the doubtful answer of before, perhaps with some days more?"""
    if series.doubt != doubt.why or series.doubted_day is None or series.doubted_value is None:
        return False
    value = doubt.values.get(series.doubted_day)
    close = settings.price_split_close
    return value is not None and 1 / close < value / series.doubted_value < close


def believed(series: PriceSeries, doubt: Doubt, now: datetime, settings: Settings) -> bool:
    """What we have can be the wrong one, so a source that stays with its answer is right in the
    end. But not with a handful of days, as for a share that was taken off the market."""
    return (
        series.doubted_since is not None
        and same_answer(series, doubt, settings)
        and now - series.doubted_since >= timedelta(days=settings.price_doubt_days)
        and len(doubt.values) >= settings.price_break_days
    )


def refuse_a_step_back(held: Sequence[Dated], history: History, settings: Settings) -> None:
    """An answer that lost some of what we have, or has it in another unit, is a broken one.
    Seen: a share that was taken off the market answers with one single day."""
    if not held:
        return
    first, last, newest = history.closes[0].day, history.closes[-1].day, held[-1].day
    if last < newest:
        raise Doubt("the newest prices are gone from the answer", history)
    # The years move on with each reading, so the oldest days may go. No others.
    begin = max(held[0].day, months_before(last, MONTHS_READ))
    begin += timedelta(days=settings.price_gap_days)
    late = any(begin < one.day < first for one in held)
    if not history.cut and (late or len(history.closes) < len(held) * settings.price_least_part):
        raise Doubt("older prices are gone from the answer", history)
    read = {close.day: close.value for close in history.closes}
    both = next((one for one in reversed(held) if one.day in read), None)
    if both:
        # A split since then divides the older prices by its size.
        size = math.prod(split.times for split in history.splits if split.day > newest)
        times = float(read[both.day] / both.value) * size
        if not 1 / settings.price_break_times < times < settings.price_break_times:
            raise Doubt("all prices are in another unit than before", history)
