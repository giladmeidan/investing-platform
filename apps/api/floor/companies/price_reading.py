"""Reads prices and stores them: all of a reading, or nothing of it."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.calculations.prices import Dated, months_before
from floor.companies.models import Price, PriceSeries
from floor.sources.prices import History, PriceError, PriceProblem

log = logging.getLogger("floor.prices")

DOLLAR = "USD/ILS"  # the symbol under which the shekels for one dollar are stored


def refresh(
    session: Session, symbol: str, source: str, read: Callable[[], History], break_times: int
) -> PriceProblem | None:
    """None when it worked. After a problem the prices are the ones from before."""
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: PriceProblem
    try:
        history = read()
        with session.begin():
            save(session, symbol, source, history, break_times)
        return None
    except PriceError as error:
        problem, why = error.problem, str(error)
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        problem, why = "odd", f"the database refused it: {type(error).__name__}"
    log.warning("reading prices failed", extra={"fields": {"symbol": symbol, "why": why}})
    with session.begin():
        series = locked(session, symbol)
        series.tried_at = datetime.now(UTC)
        series.problem = problem
    return problem


def locked(session: Session, symbol: str) -> PriceSeries:
    """The series, made if it is new. Two readings of one are stored one after the other."""
    session.execute(insert(PriceSeries).values(symbol=symbol, cut=False).on_conflict_do_nothing())
    return session.scalars(
        select(PriceSeries).where(PriceSeries.symbol == symbol).with_for_update()
    ).one()


def series_of(session: Session, symbol: str) -> PriceSeries | None:
    return session.scalars(select(PriceSeries).where(PriceSeries.symbol == symbol)).one_or_none()


def current(session: Session, series: PriceSeries | None, newest: int | None = None) -> list[Dated]:
    """The prices of the last good reading, oldest first. `newest`: only so many."""
    if series is None or series.read_at is None:
        return []
    rows = session.execute(
        select(Price.day, Price.value)
        .where(Price.series_id == series.id, Price.read_at == series.read_at)
        .order_by(Price.day.desc())
        .limit(newest)
    )
    return [Dated(day, value) for day, value in rows][::-1]


def save(session: Session, symbol: str, source: str, history: History, break_times: int) -> None:
    series = locked(session, symbol)
    if series.source == source:  # another source is a new start
        if series.currency != history.currency:
            raise PriceError("odd", f"{symbol}: the currency changed")
        refuse_a_step_back(symbol, current(session, series), history, break_times)
    now = datetime.now(UTC)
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
    series.source = source
    series.name = history.name
    series.currency = history.currency
    series.cut = history.cut
    series.read_at = series.tried_at = now
    series.problem = None


def refuse_a_step_back(
    symbol: str, held: Sequence[Dated], history: History, break_times: int
) -> None:
    """An answer that lost most of what we have, or has it in another unit, is a broken one.
    Seen: a share that was taken off the market answers with one single day."""
    if not held:
        return
    first, last = history.closes[0].day, history.closes[-1].day
    if last < held[-1].day - timedelta(days=7):
        raise PriceError("odd", f"{symbol}: the newest prices are gone from the answer")
    expected = max(held[0].day, months_before(last, 60))  # five years move on with each reading
    gone = first > expected + timedelta(days=31) or len(history.closes) < len(held) / 2
    if gone and not history.cut:
        raise PriceError("odd", f"{symbol}: most older prices are gone from the answer")
    if any(day > held[-1].day for day in history.splits):
        return  # the older prices were divided since
    read = {close.day: close.value for close in history.closes}
    both = next((one for one in reversed(held) if one.day in read), None)
    if both and not 1 / break_times < read[both.day] / both.value < break_times:
        raise PriceError("odd", f"{symbol}: all prices are in another unit than before")
