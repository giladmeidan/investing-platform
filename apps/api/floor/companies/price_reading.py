"""Reads prices and stores them: all of a reading, or nothing of it."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.calculations.prices import Dated, months_before
from floor.companies.models import Price, PriceSeries
from floor.core.settings import Settings
from floor.sources.prices import History, PriceError, PriceProblem

log = logging.getLogger("floor.prices")

DOLLAR = "USD/ILS"  # the symbol under which the shekels for one dollar are stored
MONTHS_READ = 60  # five years, which every source gives


class Doubt(PriceError):
    """The answer is whole, but does not fit the prices we have."""

    def __init__(self, detail: str) -> None:
        super().__init__("odd", detail)


def refresh(
    session: Session, symbol: str, source: str, read: Callable[[], History], settings: Settings
) -> PriceProblem | None:
    """None when it worked. After a problem the prices are the ones from before."""
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: PriceProblem
    doubt = False
    try:
        history = read()
        with session.begin():
            save(session, symbol, source, history, settings)
        return None
    except PriceError as error:
        problem, why, doubt = error.problem, str(error), isinstance(error, Doubt)
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        problem, why = "odd", f"the database refused it: {type(error).__name__}"
    log.warning("reading prices failed", extra={"fields": {"symbol": symbol, "why": why}})
    with session.begin():
        series = locked(session, symbol)
        series.tried_at = datetime.now(UTC)
        series.problem = problem
        if doubt:
            series.doubted_since = series.doubted_since or series.tried_at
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


def save(session: Session, symbol: str, source: str, history: History, settings: Settings) -> None:
    series = locked(session, symbol)
    now = datetime.now(UTC)
    if series.source == source and not believed(series, history, now, settings):
        if series.currency != history.currency:
            raise Doubt(f"{symbol}: the currency changed")
        refuse_a_step_back(symbol, current(session, symbol), history, settings)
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
    series.problem = series.doubted_since = None


def believed(series: PriceSeries, history: History, now: datetime, settings: Settings) -> bool:
    """What we have can be the wrong one, so a source that stays with its answer is right in the
    end. But not with a handful of days, as for a share that was taken off the market."""
    return (
        series.doubted_since is not None
        and now - series.doubted_since >= timedelta(days=settings.price_doubt_days)
        and len(history.closes) >= settings.price_break_days
    )


def refuse_a_step_back(
    symbol: str, held: Sequence[Dated], history: History, settings: Settings
) -> None:
    """An answer that lost some of what we have, or has it in another unit, is a broken one.
    Seen: a share that was taken off the market answers with one single day."""
    if not held:
        return
    first, last, newest = history.closes[0].day, history.closes[-1].day, held[-1].day
    if last < newest:
        raise Doubt(f"{symbol}: the newest prices are gone from the answer")
    # Five years move on with each reading.
    expected = max(held[0].day, months_before(last, MONTHS_READ))
    late = first > expected + timedelta(days=settings.price_gap_days)
    if not history.cut and (late or len(history.closes) < len(held) * settings.price_least_part):
        raise Doubt(f"{symbol}: most older prices are gone from the answer")
    read = {close.day: close.value for close in history.closes}
    both = next((one for one in reversed(held) if one.day in read), None)
    if both:
        # A split since then divides the older prices by its size.
        size = math.prod(factor for day, factor in history.splits if day > newest)
        times = float(read[both.day] / both.value) * size
        if not 1 / settings.price_break_times < times < settings.price_break_times:
            raise Doubt(f"{symbol}: all prices are in another unit than before")
