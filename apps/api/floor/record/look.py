"""Has an idea ended, and how did its share do? Code decides, from what is stored. No model.

A day that the computer slept through changes nothing: each look goes over all closes and reports
since the idea was logged, and notes the day on which it happened, not the day of the look.
Without a price that is known nothing ends: an idea whose time is up waits for the close of its
last day.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import ColumnElement, Engine, and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from floor.agents.ideas.models import Idea, IdeaTest
from floor.calculations.prices import Dated
from floor.calculations.record import Followed, WhyNot, first_below, follow, up_to
from floor.calculations.valuation import Split, is_plain
from floor.companies.models import Company, Figure, Report, ReportReading
from floor.companies.page import order
from floor.companies.price_reading import INDEX, current, splits_of
from floor.core.settings import Settings
from floor.record.models import IdeaEnd, IdeaResult
from floor.record.reports import SaidFirst, said_first
from floor.sources.prices import Index

log = logging.getLogger("floor.record")

AWAY = (OperationalError, InterfaceError)  # the database

# waiting: its day has not come. held: it passed without the test being met. unknown: it passed,
# and there is no price or report to say.
TestState = Literal["met", "waiting", "held", "unknown"]


@dataclass(frozen=True)
class Decided:
    """The price or the figure that decided, and the day it was there."""

    day: date
    value: Decimal
    currency: str | None
    label: str
    source: str
    url: str | None = None
    times: Decimal | None = None  # of a price: one share of the logged day is so many now


@dataclass(frozen=True)
class Tested:
    state: TestState
    by: Decided | None = None  # when it is met


@dataclass(frozen=True)
class Measured:
    """The share and the index from the logged day to another."""

    day: date
    close: Decimal
    times: Decimal
    index_name: Index
    index: tuple[Dated, Dated] | None  # empty: it was not read up to that day


# no_close_yet: the close of the day it ended is not known. no_new_close: none since it was logged.
# ended_at_once: it ended before there was one, so there will never be a number.
WhyNone = WhyNot | Literal["no_close_yet", "no_new_close", "ended_at_once"]


class Stored:
    """What the looks at several ideas share. Each thing is read once."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session, self.settings = session, settings
        self._closes: dict[str, list[Dated]] = {}
        self._splits: dict[str, list[Split]] = {}
        self._figures: dict[int, list[Figure]] = {}
        self._said: dict[tuple[int, str, str], list[SaidFirst]] = {}

    def closes(self, symbol: str) -> list[Dated]:
        if symbol not in self._closes:
            self._closes[symbol] = current(self.session, symbol)
        return self._closes[symbol]

    def splits(self, symbol: str) -> list[Split]:
        """Not known counts as none. If there was one, the logged day does not fit any more."""
        if symbol not in self._splits:
            self._splits[symbol] = [
                Split(one.day, one.new / one.old, is_plain(one.new, one.old))
                for one in splits_of(self.session, symbol) or []
            ]
        return self._splits[symbol]

    def figures(self, company: Company) -> list[Figure]:
        """Also the ones that a later report replaced."""
        if company.id not in self._figures:
            self._figures[company.id] = list(
                self.session.scalars(
                    select(Figure)
                    .join(Figure.report)
                    .where(Figure.company_id == company.id, Report.sec_id == company.sec_id)
                )
            )
        return self._figures[company.id]

    def said(self, company: Company, test: IdeaTest) -> list[SaidFirst]:
        key = (company.id, test.measure, test.span)
        if key not in self._said:
            self._said[key] = said_first(
                self.figures(company),
                test.measure,  # type: ignore[arg-type]  # these two: checked by the database
                test.span,  # type: ignore[arg-type]
            )
        return self._said[key]

    def followed(self, idea: Idea) -> Followed | WhyNot:
        return follow(
            Dated(idea.price_day, idea.price),
            idea.made_at.date(),
            self.closes(idea.company.ticker),
            self.splits(idea.company.ticker),
            self.settings.record_price_close,
        )


# --- Its tests


def tested(stored: Stored, idea: Idea, test: IdeaTest, today: date) -> Tested:
    if test.measure == "closing_price":
        return tested_by_price(stored, idea, test, today)
    return tested_by_report(stored, idea, test, today)


def tested_by_price(stored: Stored, idea: Idea, test: IdeaTest, today: date) -> Tested:
    followed = stored.followed(idea)
    passed = today > test.by
    if not isinstance(followed, Followed):
        return Tested("unknown" if passed else "waiting")
    if below := first_below(followed, test.value, test.by):
        return Tested("met", price_of(idea, followed, below))
    if followed.newest >= test.by:
        return Tested("held")
    return Tested("unknown" if passed else "waiting")


def price_of(idea: Idea, followed: Followed, close: Dated) -> Decided:
    return Decided(
        # A close from before the idea was made, but not read yet then, ends it at once.
        day=max(close.day, idea.made_at.date()),
        value=followed.then(close.value),
        currency=idea.price_currency,
        label=close.day.isoformat(),
        source=idea.price_source,
        times=followed.times,
    )


def tested_by_report(stored: Stored, idea: Idea, test: IdeaTest, today: date) -> Tested:
    """Counts what a report said about its own period, if that is later than the newest one when
    the idea was made, and if it was filed in time."""
    in_time = [
        one
        for one in stored.said(idea.company, test)
        if one.currency == test.currency
        and order(one.label) > order(test.from_label)
        and one.report.filed_on <= test.by
    ]
    for one in in_time:
        if one.value < test.value:
            return Tested(
                "met",
                Decided(
                    # Filed earlier, but not read yet when the idea was made.
                    day=max(one.report.filed_on, idea.made_at.date()),
                    value=one.value,
                    currency=test.currency,
                    label=one.label,
                    source=one.report.form,
                    url=one.report.url,
                ),
            )
    if today <= test.by:
        return Tested("waiting")
    return Tested("held" if in_time else "unknown")


def states_of(stored: Stored, idea: Idea, end: IdeaEnd, today: date) -> list[TestState | None]:
    """Of each test, when the idea ends. Empty: it ended before the day of that test."""

    def state_of(test: IdeaTest) -> TestState | None:
        if test.position == end.test:
            return "met"
        if test.by > end.day:
            return None
        state = tested(stored, idea, test, today).state
        return None if state == "waiting" else state

    return [state_of(test) for test in idea.tests]


# --- Its end


def end_of(stored: Stored, idea: Idea, today: date, now: datetime) -> IdeaEnd | None:
    """The first test that was met, or its last day once everything about it is known."""
    met = [
        (result.by, test.position)
        for test in idea.tests
        if (result := tested(stored, idea, test, today)).state == "met" and result.by
    ]
    if met:
        by, position = min(met, key=lambda one: (one[0].day, one[1]))
        return IdeaEnd(
            idea_id=idea.id,
            how="wrong_if",
            day=by.day,
            found_at=now,
            test=position,
            value=by.value,
            currency=by.currency,
            label=by.label,
            source=by.source,
            url=by.url,
            times=by.times,
        )
    followed = stored.followed(idea)
    if idea.ends_on is None or not isinstance(followed, Followed):
        return None
    last = up_to(followed.closes, idea.ends_on)
    if last is None or not reports_known(stored, idea, idea.ends_on):
        return None
    price = price_of(idea, followed, last)
    return IdeaEnd(
        idea_id=idea.id,
        how="time_up",
        day=idea.ends_on,
        found_at=now,
        value=price.value,
        currency=price.currency,
        label=price.label,
        source=price.source,
        times=price.times,
    )


def reports_known(stored: Stored, idea: Idea, day: date) -> bool:
    """Whether a report of the last days could still prove the idea wrong, unseen."""
    if all(test.measure == "closing_price" for test in idea.tests):
        return True
    reading = stored.session.get(ReportReading, idea.company_id)
    return (
        reading is not None
        and reading.sec_id == idea.company.sec_id
        and reading.read_at is not None
        and reading.read_at.date() > day
    )


# --- How its share did


def measured(stored: Stored, idea: Idea, until: date | None) -> Measured | WhyNone:
    """`until`: its last day. None: up to the newest close."""
    followed = stored.followed(idea)
    if not isinstance(followed, Followed):
        return followed
    gap = stored.settings.price_gap_days
    close = up_to(followed.closes, until) if until else followed.closes[-1]
    if close is None:
        return "no_close_yet"
    if close.day <= idea.price_day:
        return "ended_at_once" if until else "no_new_close"
    name: Index = "TA-125" if idea.company.market == "IL" else "S&P 500"
    points = stored.closes(INDEX[name])
    begin, end = up_to(points, idea.price_day, gap), up_to(points, close.day, gap)
    return Measured(
        day=close.day,
        close=close.value,
        times=followed.times,
        index_name=name,
        index=(begin, end) if begin and end else None,
    )


def keep_result(stored: Stored, idea: Idea, end: IdeaEnd, now: datetime) -> None:
    """Once, when the share and the index are both known up to the end."""
    found = measured(stored, idea, end.day)
    if not isinstance(found, Measured) or found.index is None:
        return
    begin, last = found.index
    row = insert(IdeaResult).values(
        idea_id=idea.id,
        made_at=now,
        day=found.day,
        close=found.close,
        times=found.times,
        index_name=found.index_name,
        index_from=begin.value,
        index_from_day=begin.day,
        index_to=last.value,
        index_to_day=last.day,
    )
    stored.session.execute(row.on_conflict_do_nothing())


# --- The looks


def unfinished() -> ColumnElement[bool]:
    """It has not ended, or its result is not known yet."""
    return and_(Idea.outcome != "none", Idea.id.not_in(select(IdeaResult.idea_id)))


def open_ideas(session: Session) -> set[int]:
    """The companies with an idea that the challenger let through and that has not ended."""
    ended = select(IdeaEnd.idea_id)
    found = select(Idea.company_id).where(
        Idea.outcome.in_(("stands", "doubts")), Idea.id.not_in(ended)
    )
    return set(session.scalars(found))


def still_followed(session: Session) -> list[Company]:
    """Companies that are off the owner's list, and have an idea whose record is not finished.
    Without their prices it would stay open for ever, and the bad ones would never count."""
    ideas = select(Idea.company_id).where(unfinished())
    return list(
        session.scalars(
            select(Company)
            .where(Company.hidden_at.is_not(None), Company.id.in_(ideas))
            .order_by(Company.position, Company.id)
        )
    )


def look_at(stored: Stored, idea: Idea, now: datetime) -> bool:
    """True: it has ended just now."""
    session = stored.session
    end = session.get(IdeaEnd, idea.id)
    is_new = False
    if end is None:
        end = end_of(stored, idea, now.date(), now)
        if end is None:
            return False
        is_new = put_end(stored, idea, end, now.date())
        end = session.get_one(IdeaEnd, idea.id)
    if session.get(IdeaResult, idea.id) is None:
        keep_result(stored, idea, end, now)
    return is_new


def put_end(stored: Stored, idea: Idea, end: IdeaEnd, today: date) -> bool:
    """False: the owner or the daily run was faster."""
    end.tests = [*states_of(stored, idea, end, today)]
    names = [column.key for column in IdeaEnd.__table__.columns]
    row = insert(IdeaEnd).values({name: getattr(end, name) for name in names})
    put = row.on_conflict_do_nothing().returning(IdeaEnd.idea_id)
    return stored.session.scalar(put) is not None


@dataclass
class Looks:
    ended: int = 0
    failed: int = 0


def look_at_all(engine: Engine, settings: Settings, clock: Callable[[], datetime]) -> Looks:
    """Every idea that has not ended, and every ended one without its result."""
    looks = Looks()
    with Session(engine, expire_on_commit=False) as session:
        wanted = session.scalars(select(Idea.id).where(unfinished()).order_by(Idea.id)).all()
        session.commit()
        stored = Stored(session, settings)
        for number in wanted:
            try:
                with session.begin():
                    looks.ended += look_at(stored, session.get_one(Idea, number), clock())
            except AWAY:
                raise
            except Exception:  # one idea's fault never stops the others
                log.exception("a look at an idea failed", extra={"fields": {"idea": number}})
                looks.failed += 1
    return looks
