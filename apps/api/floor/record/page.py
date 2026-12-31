"""What the screens show of the record: how each idea did, what ended it, what the owner said."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.ideas.models import Idea
from floor.agents.ideas.page import IdeaRow, row_of, stands
from floor.agents.ideas.shapes import Measure
from floor.agents.ideas.wrong_if import PARTS, shown_value
from floor.calculations.figures import growth
from floor.calculations.prices import Dated
from floor.companies.price_page import is_old
from floor.core.settings import Settings
from floor.record.look import Measured, Stored, TestState, WhyNone, end_of, measured, tested
from floor.record.models import IdeaCheck, IdeaEnd, IdeaFeedback, IdeaResult
from floor.sources.prices import Index

How = Literal["wrong_if", "time_up", "you_saw", "you"]
Opinion = Literal["useful", "not_useful", "knew_it"]
Reason = Literal[
    "new_to_me",
    "both_sides",
    "good_timing",
    "weak_case",
    "too_risky",
    "wrong_time_frame",
    "not_my_kind",
]


class Result(BaseModel):
    """Since the idea was logged. Changes are parts: 0.1 is 10% more. No dividends."""

    why: WhyNone | None  # why there is no number; empty: there is one
    change: float | None
    until: date | None  # the day of the close
    old: bool  # that close is old, and nothing newer was read
    # One share of the logged day is so many now. Empty: nothing happened to them.
    times: float | None
    index: Index
    index_change: float | None  # empty beside a number: the index was not read up to that day
    final: bool  # it ended, and this never changes again


class End(BaseModel):
    how: How
    day: date
    decided: str  # the price or figure that did, in words; empty when the owner ended it
    url: str | None
    reason: str  # the owner's words
    # The app has seen it, and the next daily run notes it.
    noted: bool


class RecordRow(BaseModel):
    idea: IdeaRow
    end: End | None  # empty: it is open
    waits: bool  # its time is up, and what is needed to end it is not known yet
    result: Result
    you_check: bool  # it is time for the owner to look at what only they can check
    opinion: Opinion | None


class Tally(BaseModel):
    """Of the ideas that the challenger let through, or of those that it rejected."""

    logged: int
    open: int
    ended: int
    how: dict[How, int]
    with_result: int  # of the ended ones
    above_index: int
    too_early: bool  # to judge


class Summary(BaseModel):
    kept: Tally
    rejected: Tally
    least_ended: int  # before it is not too early any more
    opinions: dict[Opinion, int]
    reasons: dict[Reason, int]


class RecordPage(BaseModel):
    summary: Summary
    rows: list[RecordRow]  # newest first
    none: list[IdeaRow]  # looks that found no reason to buy


class Feedback(BaseModel):
    opinion: Opinion
    reason: Reason | None
    note: str
    made_at: datetime


class IdeaRecord(BaseModel):
    """Beside one card."""

    row: RecordRow
    tests: list[TestState | None]  # as on the card; empty: the idea ended before its day
    checked_at: datetime | None  # when the owner last answered what only they can check
    happened: bool | None  # and what they said
    feedback: list[Feedback]  # newest first
    note_characters: int


def record_page_of(session: Session, settings: Settings, today: date, now: datetime) -> RecordPage:
    stored = Stored(session, settings)
    ideas = list(session.scalars(select(Idea).order_by(Idea.id.desc())))
    told = feedback_by_idea(session)
    rows = [
        record_row_of(stored, idea, told.get(idea.id, []), today, now)
        for idea in ideas
        if idea.outcome != "none"
    ]
    newest = [said[0] for said in told.values()]
    return RecordPage(
        summary=Summary(
            kept=tally([one for one in rows if one.idea.outcome != "rejected"], settings),
            rejected=tally([one for one in rows if one.idea.outcome == "rejected"], settings),
            least_ended=settings.record_least_ended,
            opinions=dict(Counter(one.opinion for one in newest)),
            reasons=reasons_of(newest),
        ),
        rows=rows,
        none=[row_of(idea) for idea in ideas if idea.outcome == "none"],
    )


def record_of(
    session: Session, idea: Idea, settings: Settings, today: date, now: datetime
) -> IdeaRecord:
    stored = Stored(session, settings)
    said = feedback_by_idea(session, idea.id).get(idea.id, [])
    end = session.get(IdeaEnd, idea.id)
    checks = checks_of(session, idea)
    return IdeaRecord(
        row=record_row_of(stored, idea, said, today, now),
        tests=end.tests  # type: ignore[arg-type]  # written by `look.py`
        if end
        else [tested(stored, idea, test, today).state for test in idea.tests],
        checked_at=checks[0].made_at if checks else None,
        happened=checks[0].happened if checks else None,
        feedback=said,
        note_characters=settings.record_note_characters,
    )


def record_row_of(
    stored: Stored, idea: Idea, said: Sequence[Feedback], today: date, now: datetime
) -> RecordRow:
    noted = stored.session.get(IdeaEnd, idea.id)
    end = noted or end_of(stored, idea, today, now)
    checks = checks_of(stored.session, idea)
    return RecordRow(
        idea=row_of(idea),
        end=shown_end(idea, end, noted is not None, checks) if end else None,
        waits=end is None and idea.ends_on is not None and idea.ends_on < today,
        result=result_of(stored, idea, end, today),
        you_check=must_check(idea, end, checks, today, stored.settings),
        opinion=said[0].opinion if said else None,
    )


def shown_end(idea: Idea, end: IdeaEnd, noted: bool, checks: Sequence[IdeaCheck]) -> End:
    how: How = end.how  # type: ignore[assignment]  # checked by the database
    if how == "time_up" and checks and checks[0].happened:
        how = "you_saw"  # its time was up before the owner looked
    decided = ""
    if end.value is not None and end.label is not None:
        measure: Measure = "closing_price"
        test = next((one for one in idea.tests if one.position == end.test), None)
        if test:
            measure = test.measure  # type: ignore[assignment]
        limit = test.value if test else None
        decided = exactly(measure, end.value, end.currency, limit)
        if measure == "closing_price":
            closed = date.fromisoformat(end.label)
            decided = f"closing price {decided} on {closed.day} {closed:%B %Y}, {end.source}"
            if end.times is not None and end.times != 1:
                # The source's own number is another one: it counts in the shares of its reading.
                logged = f"{idea.price_day.day} {idea.price_day:%B %Y}"
                since = f"one of them became {float(end.times):.6g}"
                decided += f" (counted in the shares of {logged}: {since})"
        else:
            words = measure.replace("_", " ")
            decided = f"{words} {decided} in {end.label}, by its report on form {end.source}"
    return End(
        how=how, day=end.day, decided=decided, url=end.url, reason=end.reason or "", noted=noted
    )


def exactly(measure: Measure, value: Decimal, currency: str | None, limit: Decimal | None) -> str:
    """As it is shown elsewhere, with more digits where those decided."""
    shown = shown_value(measure, value, currency)
    if limit is None or shown != shown_value(measure, limit, currency):
        return shown
    if measure in PARTS or currency is None:
        part = f"{(value * 100).normalize():f}%"
        return part.replace("-", "\u2212")
    # Some shares have tenths of an agora.
    return f"{currency} {value.normalize():,f}".replace("-", "\u2212")


def result_of(stored: Stored, idea: Idea, end: IdeaEnd | None, today: date) -> Result:
    kept = stored.session.get(IdeaResult, idea.id)
    found = kept_as(kept) if kept else measured(stored, idea, end.day if end else None)
    if not isinstance(found, Measured):
        name: Index = "TA-125" if idea.company.market == "IL" else "S&P 500"
        return Result(
            why=found,
            change=None,
            until=None,
            old=False,
            times=None,
            index=name,
            index_change=None,
            final=False,
        )
    change = growth(found.close * found.times, idea.price)
    index = growth(found.index[1].value, found.index[0].value) if found.index else None
    return Result(
        why=None,
        change=None if change is None else float(change),
        until=found.day,
        old=end is None and is_old(found.day, today, stored.settings),
        times=float(found.times) if found.times != 1 else None,
        index=found.index_name,
        index_change=None if index is None else float(index),
        final=kept is not None,
    )


def kept_as(kept: IdeaResult) -> Measured:
    return Measured(
        day=kept.day,
        close=kept.close,
        times=kept.times,
        index_name=kept.index_name,  # type: ignore[arg-type]  # written by `look.py`
        index=(
            Dated(kept.index_from_day, kept.index_from),
            Dated(kept.index_to_day, kept.index_to),
        ),
    )


def must_check(
    idea: Idea,
    end: IdeaEnd | None,
    checks: Sequence[IdeaCheck],
    today: date,
    settings: Settings,
) -> bool:
    """On the day of its event, and again some days before its time is up. It stays until the
    owner has answered, also when its time was up meanwhile."""
    if not any(one.part == "watch" and stands(one) for one in idea.sentences):
        return False
    if end and end.how != "time_up":
        return False
    days = [idea.event_on] if idea.event_on else []
    if idea.ends_on:
        days.append(idea.ends_on - timedelta(days=settings.record_remind_days))
    come = [day for day in days if day <= today]
    return bool(come) and not (checks and checks[0].made_at.date() >= max(come))


def tally(rows: Sequence[RecordRow], settings: Settings) -> Tally:
    ended = [one for one in rows if one.end]
    beside = [
        (one.result.change, one.result.index_change)
        for one in ended
        if one.result.change is not None and one.result.index_change is not None
    ]
    return Tally(
        logged=len(rows),
        open=len(rows) - len(ended),
        ended=len(ended),
        how=dict(Counter(one.end.how for one in ended if one.end)),
        with_result=len(beside),
        above_index=sum(share > index for share, index in beside),
        too_early=len(ended) < settings.record_least_ended,
    )


# --- What the owner said


def feedback_by_idea(session: Session, number: int | None = None) -> dict[int, list[Feedback]]:
    rows = select(IdeaFeedback).order_by(IdeaFeedback.id.desc())
    if number is not None:
        rows = rows.where(IdeaFeedback.idea_id == number)
    found: dict[int, list[Feedback]] = {}
    for row in session.scalars(rows):
        found.setdefault(row.idea_id, []).append(
            Feedback(
                opinion=row.opinion,  # type: ignore[arg-type]  # these two: checked by the database
                reason=row.reason,  # type: ignore[arg-type]
                note=row.note,
                made_at=row.made_at,
            )
        )
    return found


def reasons_now(session: Session) -> dict[Reason, int]:
    """What guides the search for ideas."""
    return reasons_of([said[0] for said in feedback_by_idea(session).values()])


def reasons_of(newest: Sequence[Feedback]) -> dict[Reason, int]:
    """The newest word on each idea, counted. This may guide the search for ideas (T016): it holds
    no word that the owner wrote."""
    return dict(Counter(one.reason for one in newest if one.reason))


def checks_of(session: Session, idea: Idea) -> list[IdeaCheck]:
    """Newest first."""
    rows = select(IdeaCheck).where(IdeaCheck.idea_id == idea.id).order_by(IdeaCheck.id.desc())
    return list(session.scalars(rows))
